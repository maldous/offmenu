# Scanner engineering

The scanner accepts an explicitly supported retail barcode only after the
implemented decoder and product checks succeed. It does not identify a product,
establish inventory truth or make an external lookup available.

## Engineering boundary

Camera access, decoder capability, browser behavior, device performance and
product lookup availability are independent conditions. Preserve user consent,
avoid uploading camera frames or photos, and retain manual entry when scanning
is unavailable. Barcode values, source identifiers and stored records remain
canonical values and are not translated.

## Acceptance

Run the affected scanner checks for a selected source change. Hardware, assistive
technology and real-device claims require separately recorded representative
evidence. Do not turn synthetic fixtures, source inspection or a successful
build into a device-performance claim. Follow
[scanner lookup availability](development/scanner-lookup-availability.md) for
the current lookup boundary.

## Physical acceptance before declaring the scanner dependable

Use the user's Android phone plus at least one iPhone/Safari device. For each supported mode, test real EAN/UPC packages, small labels, glossy/curved packages, dim and bright light, tilted/rotated labels, two identical packs and rapid sequences of different products. Record time to first accepted read, success within two seconds, false reads, duplicate additions, actual lens/resolution/focus capability and chosen working distance. Also check camera switching, permission denial, screen lock, background/foreground, offline restart and spoken feedback.

Proposed product targets (not measured results): zero incorrect identifiers or unintended duplicate additions in the acceptance set, and at least 95% of ordinary undamaged codes accepted within two seconds under normal indoor light. Test harder labels separately. If front bench mode fails, recommend a rear-camera stand, not stronger sharpening claims. If the free decoder misses targets, benchmark Scandit and Dynamsoft on exactly the same labelled samples/devices before selecting a licensed SDK. A native CameraX/ML Kit integration is a later option if browser camera-control limits dominate.
