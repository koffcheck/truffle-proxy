# Truffle Proxy v93 Stability Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Stop backend degradation over time by removing heavy background checks and making state polling cheap.

**Architecture:** Cache lightweight runtime state in Python backend and expose it via cheap `get_state()`. Keep expensive connection validation only on explicit events: proxy enable, profile switch, and manual check button. Reduce frontend timers so Decky backend stops accumulating long blocking subprocess calls.

**Tech Stack:** Python backend (`main.py`), TypeScript/React frontend (`src/index.tsx`), Rollup bundle.

---

### Task 1: Cheap backend state reads

**Files:**
- Modify: `main.py`

**Step 1:** Add cached Wi-Fi SSID state and refresh timestamp.
**Step 2:** Update cache only on a slow interval, not every `get_state()`.
**Step 3:** Make `get_state()` avoid `_runtime_probe()` and `nmcli` on every call.

### Task 2: Remove aggressive automatic proxy probing

**Files:**
- Modify: `src/index.tsx`

**Step 1:** Remove 7-second repeating `runProxyCheck()` loop.
**Step 2:** Keep manual proxy check button.
**Step 3:** Trigger proxy check only after enable and profile switch.

### Task 3: Reduce frontend polling pressure

**Files:**
- Modify: `src/index.tsx`

**Step 1:** Increase background `refresh()` interval.
**Step 2:** Preserve live uptime counter locally without backend hits every second.

### Task 4: Version and build verification

**Files:**
- Modify: `src/index.tsx`
- Build: `dist/index.js`
- Build: `index.js`
- Output: `Truffle-Proxy-decky-stable-v93.zip`

**Step 1:** Bump version to `v93`.
**Step 2:** Rebuild bundle.
**Step 3:** Verify resulting version strings and archive.
