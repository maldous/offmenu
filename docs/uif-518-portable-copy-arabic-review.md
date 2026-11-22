# UIF-518: Arabic status text for portable recipe copies

**Native linguistic review pending.** This is a draft for review, not a locale
catalogue, runtime change, accessibility certification, or translation
submission. Scope: the portable file flow at 53796e77473821856cddf5c0f5087ffcdda1a73b.

Use the already labelled portable picker and its existing polite status
region, not a new announcement region. Treat shared portable copies as
«نسخة وصفة مشتركة» and the recipient’s own library as «مكتبتك». The existing
Arabic recipe terminology includes «الوصفات» and «تم استيراد الوصفات.».
The UX wording below is Modern Standard Arabic pending native review;
adapt sentence rhythm, but preserve the visibility, ownership and no-write
meaning. Do not change meanings or translations for shared privacy, account
or scanner strings.

| Portable event | Proposed English source | Draft Arabic |
| --- | --- | --- |
| Not a portable file, unsupported envelope version, or ambiguous metadata | Choose a shared OffMenu recipe copy file, not a private recipe import. | اختر ملف نسخة وصفة مشتركة من OffMenu، وليس ملفًا للاستيراد الخاص. |
| File read/JSON format failure | This shared recipe copy file couldn’t be read. Nothing was imported. | تعذّرت قراءة ملف نسخة الوصفة المشتركة. لم يُستورد شيء. |
| Parsed envelope fails recipe validation | This shared recipe copy contains invalid recipe data. Nothing was imported. | تحتوي نسخة الوصفة المشتركة على بيانات وصفات غير صالحة. لم يُستورد شيء. |
| Source rights reject further use | The source does not allow these recipes to be copied. Nothing was imported. | لا تسمح حقوق المصدر بنسخ هذه الوصفات. لم يُستورد شيء. |
| Confirm, with at least one new copy, only after a successful save | Recipe copies were imported into your library. | تم استيراد نسخ الوصفات إلى مكتبتك. |
| Confirm, with no new records | These recipes are already in your library. | هذه الوصفات موجودة بالفعل في مكتبتك. |
| Save failure, write outcome not verified | OffMenu couldn’t confirm the import. Check your library before trying again. | تعذّر على OffMenu تأكيد الاستيراد. تحقق من مكتبتك قبل المحاولة مرة أخرى. |

Keep ordinary cancellation quiet in this change: discard the draft without
writing and let restored focus identify the current control. Do not conflate a
no-op with save success, or assert no write on an exception after commit. The
existing opt-out suppresses success and already-imported notices; it does not
hide file or save errors. Use readable localized errors rather than displaying
browser/parser exception text. Preserve a truthful, localized file-size error
rather than relabelling it as a generic read failure. Selector text remains the
existing separate portable control; its proposed Arabic label, if needed
during review, is «استيراد نسخة وصفة مشتركة».

Scope any eventual new strings to the portable branch. The in-app delivery
continues to consume message revision and consent; the private UIF-515 recipe
JSON flow keeps its own UI, status and save rules. The recovered UIF-518 source
has no UIF-515 private input: coexistence must be checked after integration,
not inferred from this proposal. Catalogue updates, if approved, should use
the normal generator, not edits to generated feeds. Render English fallback
with English language metadata while Arabic draft entries are unavailable.

After native review, test the approved messages in a genuine Arabic browser
and screen reader. Verify one intelligible announcement per outcome; correct
RTL order and brand rendering; notification opt-out; currency/size formatting
where relevant; button labels and focus at confirmation, cancel and late
failure; no duplicate popup; no announcement or data from a stale selection.
Use fixture files only. Reuse the already recorded nine component checks and
browser component walkthrough; those checks do not establish native wording,
screen-reader announcements, real reconnect, or combined private/portable
acceptance.
