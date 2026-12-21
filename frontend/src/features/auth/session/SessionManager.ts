import type { AuthBridge } from "@/lib/api/authBridge";
import { ApiError, NetworkError } from "@/lib/api/errors";

import {
  changePasswordRequest,
  loginRequest,
  logoutRequest,
  refreshRequest,
  verifyRegistrationRequest,
} from "../api";
import type { TokenResponse, User } from "../schemas";

export type SessionState =
  | { status: "restoring" }
  | { status: "unreachable" }
  | { status: "signed_out"; reason: "initial" | "ended" | "logged_out" }
  | { status: "signed_in"; user: User };

type ExchangeOutcome = "signed_in" | "rejected" | "unavailable";

const REFRESH_IN_PROGRESS_RETRY_MS = 1000;

interface SessionManagerOptions {
  onSignedOut: () => void;
  wait?: (milliseconds: number) => Promise<void>;
}

function defaultWait(milliseconds: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, milliseconds);
  });
}

export class SessionManager {
  readonly #onSignedOut: () => void;
  readonly #wait: (milliseconds: number) => Promise<void>;
  readonly #listeners = new Set<() => void>();
  #state: SessionState = { status: "restoring" };
  #accessToken: string | null = null;
  #started: Promise<void> | null = null;
  #refreshing: Promise<boolean> | null = null;

  constructor(options: SessionManagerOptions) {
    this.#onSignedOut = options.onSignedOut;
    this.#wait = options.wait ?? defaultWait;
  }

  getState = (): SessionState => this.#state;

  subscribe = (listener: () => void): (() => void) => {
    this.#listeners.add(listener);
    return () => {
      this.#listeners.delete(listener);
    };
  };

  getAccessToken(): string | null {
    return this.#accessToken;
  }

  bridge(): AuthBridge {
    return {
      getAccessToken: () => this.getAccessToken(),
      refreshAccessToken: () => this.refreshAccessToken(),
    };
  }

  start(): Promise<void> {
    this.#started ??= this.#restore();
    return this.#started;
  }

  retryRestore(): Promise<void> {
    this.#started = this.#restore();
    return this.#started;
  }

  async login(email: string, password: string): Promise<void> {
    this.#applyTokens(await loginRequest(email, password));
  }

  async completeRegistration(email: string, code: string): Promise<void> {
    this.#applyTokens(await verifyRegistrationRequest(email, code));
  }

  async changePassword(currentPassword: string, newPassword: string): Promise<void> {
    this.#applyTokens(await changePasswordRequest(currentPassword, newPassword));
  }

  async logout(): Promise<{ serverConfirmed: boolean }> {
    let serverConfirmed = true;
    try {
      await logoutRequest();
    } catch (error) {
      if (!(error instanceof ApiError || error instanceof NetworkError)) throw error;
      serverConfirmed = false;
    }
    this.#clearSession("logged_out");
    return { serverConfirmed };
  }

  refreshAccessToken(): Promise<boolean> {
    this.#refreshing ??= this.#refreshAndSettle().finally(() => {
      this.#refreshing = null;
    });
    return this.#refreshing;
  }

  async #restore(): Promise<void> {
    this.#setState({ status: "restoring" });
    const outcome = await this.#exchangeRefreshCookie();
    if (outcome === "rejected") this.#setState({ status: "signed_out", reason: "initial" });
    else if (outcome === "unavailable") this.#setState({ status: "unreachable" });
  }

  async #refreshAndSettle(): Promise<boolean> {
    const outcome = await this.#exchangeRefreshCookie();
    if (outcome === "rejected") this.#clearSession("ended");
    return outcome === "signed_in";
  }

  async #exchangeRefreshCookie(): Promise<ExchangeOutcome> {
    for (let attempt = 0; attempt < 2; attempt += 1) {
      try {
        this.#applyTokens(await refreshRequest());
        return "signed_in";
      } catch (error) {
        const anotherTabIsRefreshing =
          error instanceof ApiError && error.code === "refresh_in_progress";
        if (anotherTabIsRefreshing && attempt === 0) {
          await this.#wait(REFRESH_IN_PROGRESS_RETRY_MS);
          continue;
        }
        const cookieRejected = error instanceof ApiError && error.status === 401;
        return cookieRejected && !anotherTabIsRefreshing ? "rejected" : "unavailable";
      }
    }
    return "unavailable";
  }

  #applyTokens(tokens: TokenResponse): void {
    this.#accessToken = tokens.access_token;
    this.#setState({ status: "signed_in", user: tokens.user });
  }

  #clearSession(reason: "ended" | "logged_out"): void {
    this.#accessToken = null;
    this.#setState({ status: "signed_out", reason });
    this.#onSignedOut();
  }

  #setState(state: SessionState): void {
    this.#state = state;
    for (const listener of this.#listeners) listener();
  }
}
