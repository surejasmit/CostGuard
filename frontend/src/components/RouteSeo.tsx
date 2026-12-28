import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import {
  BRAND_NAME,
  OG_IMAGE_URL,
  SITE_ORIGIN,
  resolveRouteSeo,
} from "@/content/seoRoutes";

function upsertMeta(attrName: "name" | "property", attrValue: string, content: string) {
  let el = document.head.querySelector<HTMLMetaElement>(`meta[${attrName}="${attrValue}"]`);
  if (!el) {
    el = document.createElement("meta");
    el.setAttribute(attrName, attrValue);
    document.head.appendChild(el);
  }
  el.setAttribute("content", content);
}

function upsertCanonical(href: string) {
  let el = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  if (!el) {
    el = document.createElement("link");
    el.setAttribute("rel", "canonical");
    document.head.appendChild(el);
  }
  el.setAttribute("href", href);
}

/**
 * Synchronizes document title, meta description, Open Graph/Twitter tags, and canonical URL
 * per route so search crawlers see distinct metadata on every public page.
 */
export function RouteSeo() {
  const { pathname } = useLocation();

  useEffect(() => {
    const seo = resolveRouteSeo(pathname);
    const canonicalUrl = `${SITE_ORIGIN}${seo.canonicalPath === "/" ? "/" : seo.canonicalPath}`;

    document.title = seo.title;
    upsertCanonical(canonicalUrl);
    upsertMeta("name", "description", seo.description);
    upsertMeta("name", "robots", seo.robots);

    upsertMeta("property", "og:site_name", BRAND_NAME);
    upsertMeta("property", "og:type", "website");
    upsertMeta("property", "og:url", canonicalUrl);
    upsertMeta("property", "og:title", seo.title);
    upsertMeta("property", "og:description", seo.description);
    upsertMeta("property", "og:image", OG_IMAGE_URL);

    upsertMeta("name", "twitter:card", "summary_large_image");
    upsertMeta("name", "twitter:title", seo.title);
    upsertMeta("name", "twitter:description", seo.description);
    upsertMeta("name", "twitter:image", OG_IMAGE_URL);
  }, [pathname]);

  return null;
}
