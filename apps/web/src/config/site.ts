export const DEFAULT_SITE_URL = "https://localbrain.anvilwolf.com";

export function resolveSiteUrl(override?: string): string {
  const raw =
    override ??
    (typeof process !== "undefined" ? process.env.SITE_URL : undefined) ??
    DEFAULT_SITE_URL;
  return raw.replace(/\/+$/, "");
}

export const SITE_URL = resolveSiteUrl();
