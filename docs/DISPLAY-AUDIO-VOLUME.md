# Native external-display brightness and display audio

With `nvrmfbddc=1`, NVRMFB publishes the standard IOKit brightness parameter for an external display that answers MCCS
VCP `0x10`. The macOS brightness slider and brightness keys then drive the monitor through the existing NVRM DDC transport.
The control is not installed when another handler already owns brightness. NVRMFB also publishes the EDID product name as
`NVRMDisplayProductName`, which helps distinguish sockets where the external monitor changes.

Display audio remains on the project's existing AppleHDA path. `nmhdavol=1` enables the volume and mute controls through
NMHDA; this feature branch does not add a separate NMXAudio product or a hardware MCCS volume control.

## Brightness

- The handler reads the monitor's current value and maximum once, then writes only values inside that reported range.
- Hotplug bumps a per-display generation, so a delayed write for the old sink is discarded rather than sent to a new one.
- Writes use a dedicated thread call and a sink lock. They do not ride the frame-flip path, so a busy head cannot starve
  a slider change.
- A read leaves 40 ms before a brightness write to this sink. A newer slider request replaces the pending value instead of
  queueing a burst.
- A monitor that does not implement brightness stops retrying when it explicitly reports the VCP unsupported. A monitor
  that is still starting may be retried with backoff for about 26 seconds.

`tools/test_fb_external_controls.py`, `tools/test_fb_ddc.py` and `tools/test_nvrmfb_hotplug_lifecycle.py` cover request
framing, reply validation, routing, sink generations, hotplug invalidation and teardown admission on the host.

## Display audio

A display connected to an NVIDIA card gets an audio output from NMHDA, but the sink has no codec volume, so macOS shows
no slider for it and the keyboard volume keys do nothing. `nmhdavol=1` on the boot line adds the missing AppleHDA controls.

- When `AppleHDAEngineOutputDP` engines are published (one per display with audio), NMHDA adds a master level control
  (0 to 100) and a master mute control to each, through IOAudioFamily's public classes. They appear in Sound settings, the
  menu bar and for the keyboard keys like any other output.
- The value is applied in software: after the engine writes a window of samples into its ring (`clipOutputSamples`), NMHDA
  scales that window. Level 100 touches nothing. The curve is the cube of the level fraction (50 is about -18 dB).
  16-bit, packed 24-bit, 32-bit integer and 32-bit float samples are handled; any other format is left alone.
- Nothing reads or writes the layout of Apple's private classes. Engines are recognised by class name, and the two
  control constructors are looked up by name in the loaded IOAudioFamily image. If either lookup or the hook fails, no
  control is added.

## Proof and what is not proved

- `tools/test_nmhda_gain.py` runs the arithmetic on the host (unity, mute, curve, each sample format, ring windows, refusal of
  unknown formats). `kexts/NMHDA/nmhda_volume.cpp` compiles against the SDK's kernel headers with no new warnings of its own.
- Not proved without a display on an NVIDIA card: that `addDefaultAudioControl` is accepted for an engine that is already
  running, and that the symbol `AppleHDAEngine::clipOutputSamples` exists in the AppleHDA of macOS 15 and 26.

## First run on hardware

1. Boot with `nvrmfbddc=1`; the monitor should gain a macOS brightness slider that changes its hardware brightness.
2. Boot with `nmhdavol=1`. `sysctl debug.nmhda` should list `sample hook installed`, `watching for display audio engines`
   and, for each display, `controls on AppleHDAEngineOutputDP engine -> 0x0`.
3. Select the display in Sound settings: the output volume slider should appear and change the loudness; mute silences it.
4. If a line says the hook could not be installed or a control was refused, send `debug.nmhda` with the report; the default
   (flag absent) path is unchanged.
