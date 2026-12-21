const SAFE_PATH_PATTERN = /^\/(?![/\\])[A-Za-z0-9\-._~%!$&'()*+,;=:@/?#[\]]*$/;
const LOGIN_PATH = "/login";

export function safeNextPath(value: string | null): string {
  if (value === null || !SAFE_PATH_PATTERN.test(value)) return "/";
  if (value === LOGIN_PATH || value.startsWith(`${LOGIN_PATH}?`)) return "/";
  return value;
}

export function loginPathFor(pathname: string, search: string): string {
  const target = `${pathname}${search}`;
  return target === "/" ? LOGIN_PATH : `${LOGIN_PATH}?next=${encodeURIComponent(target)}`;
}
