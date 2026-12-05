/**
 * Proportional scaling for the two discussion/session popovers.
 *
 * Formula: scale = clamp(viewportHeight / 900, 0.71, 1.0)
 * - 900px and taller stays at 1.0, so the frozen 1440×900 measurements are the
 *   reference size and nothing grows past it.
 * - 0.71 is the floor; below ~639px height the menus stop shrinking so they
 *   stay legible and clickable instead of becoming a thumbnail.
 * - The width scales by the same factor because the popovers keep a fixed
 *   layout width (the avatar menu stays content-fit with a 184px pre-scale floor).
 */

export const MENU_SCALE_BASE_HEIGHT = 900
export const MENU_SCALE_MIN = 0.71
export const MENU_SCALE_MAX = 1

export type MenuScaleSide = "top" | "bottom"

export function menuScaleForViewportHeight(viewportHeight: number): number {
  const height = Number.isFinite(viewportHeight) && viewportHeight > 0
    ? viewportHeight
    : MENU_SCALE_BASE_HEIGHT
  return Math.min(MENU_SCALE_MAX, Math.max(MENU_SCALE_MIN, height / MENU_SCALE_BASE_HEIGHT))
}

/**
 * A `side="top"` menu is anchored by its bottom edge, so it must scale from the
 * bottom-left to stay attached to the composer. `side="bottom"` is anchored by
 * its top edge and scales from top-left. Align is `start` on both menus.
 */
export function menuTransformOrigin(side: MenuScaleSide): "bottom left" | "top left" {
  return side === "top" ? "bottom left" : "top left"
}

export function menuScaleStyle(side: MenuScaleSide, viewportHeight: number): {
  transform: string
  transformOrigin: "bottom left" | "top left"
} {
  return {
    transform: `scale(${menuScaleForViewportHeight(viewportHeight)})`,
    transformOrigin: menuTransformOrigin(side),
  }
}

export function scaledMenuSize(
  size: { width: number; height: number },
  viewportHeight: number,
): { width: number; height: number; scale: number } {
  const scale = menuScaleForViewportHeight(viewportHeight)
  return { width: size.width * scale, height: size.height * scale, scale }
}

export function menuViewportShare(
  size: { width: number; height: number },
  viewport: { width: number; height: number },
): { width: number; height: number } {
  return {
    width: viewport.width > 0 ? (size.width / viewport.width) * 100 : 0,
    height: viewport.height > 0 ? (size.height / viewport.height) * 100 : 0,
  }
}
