export interface AuthBridge {
  getAccessToken(): string | null;
  refreshAccessToken(): Promise<boolean>;
}

let currentBridge: AuthBridge | null = null;

export function setAuthBridge(bridge: AuthBridge | null): void {
  currentBridge = bridge;
}

export function getAuthBridge(): AuthBridge | null {
  return currentBridge;
}
