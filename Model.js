.pragma library

// Presets carry the feel; the panel only edits speed, style and spring.
// Tahoe mirrors the macOS curves from omarchy-undercover's mac-mode.lua:
//   workspaces  slide,   macEase   (0.25, 1.0, 0.5, 1.0), 500ms matched In/Out
//   scratchpad  slide bottom from the bottom, macSpring in (0.10, 0.90, 0.20, 1.0)
//               and macEase out.
// The workspace leaves share one speed and curve so Hyprland's leaving and
// entering workspaces stay adjacent during the slide (Undercover's 5 -> 4
// ratio leaves a wallpaper gap between them).
// The scratchpad speed is the one deliberate deviation: Undercover uses 500ms
// in / 400ms out, which is slower than the 300ms / 200ms special workspace
// animation Omarchy shipped in qconsole.lua. This preset uses 320ms in / 256ms
// out so the macSpring curve keeps its fast start without the long settling
// tail. Set the Speed slider to 0.50 s to get the exact Undercover timing; the
// reasoning is recorded in context/animation-timing.md.
// Workspace switches use Undercover's macEase bezier by default. Undercover
// does not put a spring on the workspace switch itself; that belongs to the
// other leaves (specialWorkspaceIn, windowsIn, layersIn). The panel therefore
// adds an optional native Hyprland spring curve (type = "spring") for the
// workspace switch. Its stiffness and damping come from the Speed slider and
// a preset bounce (damping ratio = 1 - bounce / 100), following the same
// duration/bounce mapping used by Hyprland spring curves elsewhere.
//
// iOS is the springy sheet variant: a cubic bezier whose control point y is
// above 1 gives about 2.6% overshoot on open, then eases back to rest.

var PRESETS = {
  tahoe: {
    label: "presetTahoe",
    hint: "presetTahoeHint",
    workspace: {
      speedMs: 500,
      style: "slide",
      spring: false,
      springBounce: 8,
      smooth: [0.25, 1.0, 0.5, 1.0]
    },
    scratchpad: {
      speedMs: 320,
      style: "bottom",
      spring: true,
      smooth: [0.25, 1.0, 0.5, 1.0],
      springCurve: [0.10, 0.90, 0.20, 1.0]
    }
  },
  ios: {
    label: "presetIos",
    hint: "presetIosHint",
    workspace: {
      speedMs: 420,
      style: "slide",
      spring: false,
      springBounce: 15,
      smooth: [0.22, 1.0, 0.36, 1.0]
    },
    scratchpad: {
      speedMs: 480,
      style: "bottom",
      spring: true,
      smooth: [0.25, 1.0, 0.5, 1.0],
      springCurve: [0.20, 1.28, 0.35, 1.0]
    }
  },
  snappy: {
    label: "presetSnappy",
    hint: "presetSnappyHint",
    workspace: {
      speedMs: 240,
      style: "slide",
      spring: false,
      springBounce: 2,
      smooth: [0.20, 0.90, 0.30, 1.0]
    },
    scratchpad: {
      speedMs: 260,
      style: "bottom",
      spring: false,
      smooth: [0.20, 0.90, 0.30, 1.0],
      springCurve: [0.18, 1.10, 0.32, 1.0]
    }
  }
}

var PRESET_ORDER = ["tahoe", "ios", "snappy"]
var WORKSPACE_STYLES = ["slide", "fade", "slidefade"]
var SCRATCHPAD_STYLES = ["bottom", "top", "fade"]

function validPreset(id) {
  return typeof id === "string" && Object.prototype.hasOwnProperty.call(PRESETS, id) ? id : "tahoe"
}

function curvesFor(presetId, kind, spring) {
  var key = validPreset(presetId)
  var p = PRESETS[key][kind]
  var smooth = p.smooth.slice(0, 4)
  if (kind === "scratchpad" && spring === true) {
    return { inCurve: p.springCurve.slice(0, 4), outCurve: smooth }
  }
  return { inCurve: smooth, outCurve: smooth }
}

function stateForPreset(presetId) {
  var key = validPreset(presetId)
  var ws = PRESETS[key].workspace
  var sp = PRESETS[key].scratchpad
  var wsCurves = curvesFor(key, "workspace", false)
  var spCurves = curvesFor(key, "scratchpad", sp.spring)
  return {
    version: 1,
    preset: key,
    basePreset: key,
    wraparound: false,
    workspace: {
      speedMs: ws.speedMs,
      style: ws.style,
      spring: ws.spring,
      springBounce: ws.springBounce,
      inCurve: wsCurves.inCurve,
      outCurve: wsCurves.outCurve
    },
    scratchpad: {
      speedMs: sp.speedMs,
      style: sp.style,
      spring: sp.spring,
      inCurve: spCurves.inCurve,
      outCurve: spCurves.outCurve
    }
  }
}

function presetOptions() {
  return PRESET_ORDER.map(function(id) {
    return { label: PRESETS[id].label, value: id }
  })
}

function workspaceStyleOptions() {
  return [
    { label: "styleSlide", value: "slide" },
    { label: "styleFade", value: "fade" },
    { label: "styleSlideFade", value: "slidefade" }
  ]
}

function scratchpadStyleOptions() {
  return [
    { label: "styleBottom", value: "bottom" },
    { label: "styleTop", value: "top" },
    { label: "styleFade", value: "fade" }
  ]
}

function isFiniteNumber(value) {
  return typeof value === "number" && isFinite(value)
}

function numberOr(value, fallback) {
  var n = Number(value)
  return isFinite(n) ? n : fallback
}

function clamp(value, low, high) {
  return Math.max(low, Math.min(high, value))
}

function normalizeSpeed(value, fallback) {
  var ms = numberOr(value, fallback)
  ms = Math.round(ms / 10) * 10
  return clamp(ms, 120, 1200)
}

function normalizeCurve(value, fallback) {
  if (!Array.isArray(value) || value.length !== 4) return fallback.slice(0, 4)
  for (var i = 0; i < 4; i++) {
    if (!isFiniteNumber(Number(value[i]))) return fallback.slice(0, 4)
  }
  return [
    clamp(Number(value[0]), 0.0, 1.0),
    clamp(Number(value[1]), 0.0, 1.5),
    clamp(Number(value[2]), 0.0, 1.0),
    clamp(Number(value[3]), 0.0, 1.5)
  ]
}

function normalizeStyle(value, allowed, fallback) {
  return allowed.indexOf(value) === -1 ? fallback : value
}

function normalizeState(raw) {
  var input = raw && typeof raw === "object" ? raw : {}
  var base = validPreset(input.basePreset || input.preset)
  var defaults = stateForPreset(base)
  var preset = input.preset === "custom" ? "custom" : validPreset(input.preset)
  var wsIn = input.workspace || {}
  var spIn = input.scratchpad || {}
  var wsSpeed = normalizeSpeed(wsIn.speedMs, defaults.workspace.speedMs)
  var spSpeed = normalizeSpeed(spIn.speedMs, defaults.scratchpad.speedMs)
  var wsStyle = normalizeStyle(wsIn.style, WORKSPACE_STYLES, defaults.workspace.style)
  var spStyle = normalizeStyle(spIn.style, SCRATCHPAD_STYLES, defaults.scratchpad.style)
  var spSpring = typeof spIn.spring === "boolean" ? spIn.spring : defaults.scratchpad.spring
  var wsSpring = typeof wsIn.spring === "boolean" ? wsIn.spring : defaults.workspace.spring
  var wsBounce = numberOr(wsIn.springBounce, defaults.workspace.springBounce)
  wsBounce = Math.round(clamp(wsBounce, 0, 40))
  var wsInCurve = normalizeCurve(wsIn.inCurve, defaults.workspace.inCurve)
  var wsOutCurve = normalizeCurve(wsIn.outCurve, wsInCurve)
  var spInCurve = normalizeCurve(spIn.inCurve, defaults.scratchpad.inCurve)
  var spOutCurve = normalizeCurve(spIn.outCurve, spInCurve)
  var wraparound = typeof input.wraparound === "boolean" ? input.wraparound : false
  return {
    version: 1,
    preset: preset,
    basePreset: base,
    wraparound: wraparound,
    workspace: {
      speedMs: wsSpeed,
      style: wsStyle,
      spring: wsSpring,
      springBounce: wsBounce,
      inCurve: wsInCurve,
      outCurve: wsOutCurve
    },
    scratchpad: {
      speedMs: spSpeed,
      style: spStyle,
      spring: spSpring,
      inCurve: spInCurve,
      outCurve: spOutCurve
    }
  }
}

function outSpeedMs(speedMs) {
  return Math.max(80, Math.round(speedMs * 0.8))
}

// Cubic bezier evaluation for the preview: Hyprland allows control points
// with y outside [0, 1] (spring overshoot), which QML's Easing.Bezier clamps.
function bezierCoord(a, b, t) {
  var mt = 1 - t
  return 3 * mt * mt * t * a + 3 * mt * t * t * b + t * t * t
}

function bezierValue(curve, x) {
  if (!curve || curve.length !== 4) return x
  var cx = clamp(x, 0, 1)
  var lo = 0
  var hi = 1
  for (var i = 0; i < 24; i++) {
    var mid = (lo + hi) / 2
    if (bezierCoord(curve[0], curve[2], mid) < cx) lo = mid
    else hi = mid
  }
  return bezierCoord(curve[1], curve[3], (lo + hi) / 2)
}

// Hyprland spring curve helpers. mass = 1, stiffness = (2*pi/duration)^2 and
// damping = 4*pi*(1 - bounce/100)/duration, matching Hyprland's duration and
// bounce convention (damping ratio = 1 - bounce/100).
function springParams(speedMs, bounce) {
  var d = Math.max(0.05, speedMs / 1000)
  return {
    stiffness: Math.pow(2 * Math.PI / d, 2),
    damping: 4 * Math.PI * (1 - clamp(bounce, 0, 40) / 100) / d
  }
}

function springProgressAt(speedMs, bounce, elapsedMs) {
  var d = Math.max(0.05, speedMs / 1000)
  var w0 = 2 * Math.PI / d
  var z = 1 - clamp(bounce, 0, 40) / 100
  var t = Math.max(0, elapsedMs) / 1000
  if (z >= 0.9999) return 1 - Math.exp(-w0 * t) * (1 + w0 * t)
  var wd = w0 * Math.sqrt(1 - z * z)
  var decay = Math.exp(-z * w0 * t)
  return 1 - decay * (Math.cos(wd * t) + (z / Math.sqrt(1 - z * z)) * Math.sin(wd * t))
}

// Time until the spring envelope is inside 0.2% of the target.
function springSettleMs(speedMs, bounce) {
  var d = Math.max(0.05, speedMs / 1000)
  var w0 = 2 * Math.PI / d
  var z = 1 - clamp(bounce, 0, 40) / 100
  if (z >= 0.9999) return Math.round(Math.min(4000, Math.max(speedMs, d * 1000 * 1.2)))
  var amp = Math.sqrt(1 + Math.pow(z / Math.sqrt(1 - z * z), 2))
  var settle = Math.log(amp / 0.002) / (z * w0) * 1000
  return Math.round(clamp(settle, speedMs, 4000))
}
