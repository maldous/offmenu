# Type a barcode when the camera is blocked

In the main OffMenu app, open **Scan groceries**, then **Open my checkout**.
If the camera is blocked, leave it off and open **Type or use a USB / Bluetooth
scanner**. Select the **Barcode** field and type the printed digits, including
any leading zeros. If you already have a compatible scanner that types into
the field, you can use it there. Choose **Find**.

If you see **Enter a barcode with 4–32 digits**, return to **Barcode**, correct
the value and choose **Find** again. A value rejected by this check is not added
to the checkout. An unknown item shown on the draft receipt is not a verified
product match. Check the package and review the draft before confirming any
pantry change; use **Void last item** if the unwanted item is the latest one.

To try the camera instead, allow it in your browser’s site settings and retry.
You do not need to allow it to type a barcode.

## Review notes (not help copy)

- Applies to the main app Guest checkout at exact source `b804dd43`, not the
  separate retained scanner's **Type code** dialog. Existing
  [scanner guide](../scanner-user-guide.md) describes that different screen.
- Local compact Chromium with denied camera showed this typed control.
  The baseline invalid submission retained the value while focus stayed
  on Find; one Shift+Tab returned to Barcode.
- The proposed local QA source `8fb6442` automatically returns focus to
  Barcode and prevents an older response from replacing the validation
  message. Do not document automatic focus on installed editions until the
  published source is established. No hardware pairing, physical camera,
  unified Gold no-match or deployed behavior was qualified.
