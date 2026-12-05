import assert from "node:assert/strict"
import test from "node:test"

import {
  MENU_SCALE_BASE_HEIGHT,
  MENU_SCALE_MIN,
  menuScaleForViewportHeight,
  menuScaleStyle,
  menuTransformOrigin,
  menuViewportShare,
  scaledMenuSize,
} from "../src/features/team/menu-scale.ts"

const close = (actual, expected, epsilon = 1e-9) =>
  assert.ok(Math.abs(actual - expected) <= epsilon, `${actual} != ${expected}`)

test("menu scale is clamp(viewportHeight / 900, 0.71, 1.0)", () => {
  assert.equal(MENU_SCALE_BASE_HEIGHT, 900)
  assert.equal(MENU_SCALE_MIN, 0.71)
  assert.equal(menuScaleForViewportHeight(900), 1)
  assert.equal(menuScaleForViewportHeight(1080), 1)
  close(menuScaleForViewportHeight(768), 768 / 900)
  close(menuScaleForViewportHeight(720), 0.8)
  assert.equal(menuScaleForViewportHeight(639), 0.71)
  assert.equal(menuScaleForViewportHeight(600), 0.71)
  assert.equal(menuScaleForViewportHeight(390), 0.71)
})

test("the scale never exceeds the frozen 900px reference or collapses past the floor", () => {
  for (const height of [0, -1, Number.NaN, Number.POSITIVE_INFINITY]) {
    assert.equal(menuScaleForViewportHeight(height), 1, `invalid height ${height}`)
  }
  for (let height = 1; height <= 2000; height += 7) {
    const scale = menuScaleForViewportHeight(height)
    assert.ok(scale >= 0.71 && scale <= 1, `height ${height} -> ${scale}`)
  }
})

test("transform origin keeps the menu edge attached to its trigger", () => {
  assert.equal(menuTransformOrigin("top"), "bottom left")
  assert.equal(menuTransformOrigin("bottom"), "top left")
  assert.deepEqual(menuScaleStyle("top", 720), {
    transform: "scale(0.8)",
    transformOrigin: "bottom left",
  })
  assert.deepEqual(menuScaleStyle("bottom", 720), {
    transform: "scale(0.8)",
    transformOrigin: "top left",
  })
})

test("baseline 1440x900 sizes scale proportionally at each verified viewport", () => {
  // Frozen measurements: discussion plus 280x417.5625, avatar 260.0469x234.
  const plus = scaledMenuSize({ width: 280, height: 417.5625 }, 900)
  assert.deepEqual(plus, { width: 280, height: 417.5625, scale: 1 })
  layout(plus, 1440, 900)

  layout(scaledMenuSize({ width: 280, height: 417.5625 }, 768), 1440, 768)
  layout(scaledMenuSize({ width: 280, height: 417.5625 }, 720), 1280, 720)
  layout(scaledMenuSize({ width: 280, height: 417.5625 }, 600), 1440, 600)

  // The height share is constant above the clamp: the menu tracks the window.
  close(menuViewportShare(scaledMenuSize({ width: 280, height: 417.5625 }, 768), { width: 1440, height: 768 }).height, 417.5625 / 900 * 100)
  close(menuViewportShare(scaledMenuSize({ width: 280, height: 417.5625 }, 720), { width: 1280, height: 720 }).width, (280 * 0.8) / 1280 * 100)
})

function layout(size, viewportWidth, viewportHeight) {
  close(size.scale, Math.min(1, Math.max(0.71, viewportHeight / 900)))
  close(size.width, 280 * size.scale)
  close(size.height, 417.5625 * size.scale)
  const share = menuViewportShare(size, { width: viewportWidth, height: viewportHeight })
  assert.ok(share.width > 0 && share.width < 25, `width share ${share.width}`)
  assert.ok(share.height > 0 && share.height < 55, `height share ${share.height}`)
  return share
}
