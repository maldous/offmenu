# OffMenu phone client

The Android and iPhone targets share a locally bundled Guest receiving client.
A guest can choose a barcode photo or enter the printed digits, choose a shelf
and receive one pack. The pantry is stored on this device. A pack count carries
no inferred weight, nutrition or product identity. The decoder runs locally.
There is no selected mobile Gold catalogue edition in this configuration.

From the repository root, use Node 24.22.3 and the root dependency lock.

```sh
npm ci
node scripts/build-phone.mjs
node --test --test-isolation=none tests/web/phone-package.test.mjs
```

The builder writes seven static assets to an empty `dist/phone` directory.
For a second build, pass a fresh directory to the script and compare the two
directories with `diff -qr`. The package test builds into temporary directories,
checks the archive inputs, decodes an EAN-13 fixture using the bundled worker
and WebAssembly, and exercises Guest receiving and reload with simulated DOM
and storage. Use a platform WebView to qualify camera access, file selection,
storage persistence and accessibility.

The Capacitor configuration in this directory uses `app.offmenu.guest` as a
provisional local test identifier. The manifest pins the four Capacitor packages
to 8.0.0. Native project generation needs those dependencies and a reviewed
transitive lock. On a provisioned host, run the Capacitor CLI from this directory
so both targets use the same web assets. The native projects, simulator suites,
device support matrix and distribution identifiers still need qualification.
