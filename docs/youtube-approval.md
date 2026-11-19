# YouTube Data API approval packet

Checked against the public form and policies on 19 November 2026. This packet
prepares one application for the Hissiyat client. It has not been submitted.

## Readiness decision

Hissiyat is a local undergraduate research prototype. The YouTube code accepts
only supplied fictional comment pages in tests. It has no API transport, key
configuration, YouTube source in the workspace, live comment processing,
YouTube-derived metrics, or YouTube report path. It discards fixture text and
author metadata and projects source-distinct, non-live links. The existing
Google Trends key and local Qwen workflow are for other approved uses.

The written material is ready for the owner to review. Sending a complete
application still requires an owner-controlled Cloud project, genuine HTTPS
access and privacy links or a reviewer-approved local alternative, finalized
terms and privacy disclosures, a working deletion request channel, and actual
review evidence. The current demo cannot demonstrate a working YouTube feature,
policy acceptance, live quota accounting, or YouTube content attribution.
The signed-in form and its conditional fields have not been exercised. The
owner can ask how YouTube reviews a local prototype before preparing access
or evidence. [Current form](https://support.google.com/youtube/contact/yt_api_form)

## Cloud setup and approval sequence

1. The owner signs into Google Cloud, creates or selects a project under the
   correct applicant's control, and enables **YouTube Data API v3** in **APIs &
   Services → Library**. Record its numeric project number in the Console. Use
   one dedicated YouTube project for Hissiyat if possible. This isolates quotas,
   audit scope and credentials without spreading one use case across projects.
2. For public, read-only video comments, the planned server uses a new API key
   restricted to YouTube Data API v3. User OAuth is unnecessary for the planned
   scope. Leave the existing Trends key in place. Keep the new key in server-side
   secret storage, outside source control, browser code, links and logs. Where
   a stable backend egress IP is available, apply that application restriction.
   Google matches external IPs. A local browser address cannot provide that
   restriction. [YouTube authentication](https://developers.google.com/youtube/data/guides/authentication), [Google Cloud key restrictions](https://docs.cloud.google.com/docs/authentication/api-keys)
3. Use the YouTube API compliance audit and quota extension form. Select
   **Analytics & Reporting** in section 5 and complete the acknowledgment for
   the derived-metrics amendment. Include the academic context in the answers.
   YouTube determines eligibility after review. Record the accepted project and
   scope before any real YouTube NLP, sentiment estimates or Qwen analysis of
   YouTube-derived findings. Those remain disabled while approval is pending.
   [Audit instructions](https://developers.google.com/youtube/data/guides/quota_and_compliance_audits), [Derived-metrics policy](https://developers.google.com/youtube/terms/derived-metrics-policy), [Developer policy guide](https://developers.google.com/youtube/terms/developer-policies-guide)
4. Undergraduate affiliation alone supplies no exemption from the audit,
   amendment or developer policies. The separate YouTube Researcher Program
   targets eligible higher-education researchers, including students. Its
   published country list currently omits Türkiye, and the program requires
   public availability of findings. Confirm eligibility with YouTube before
   relying on that separate route. [Program eligibility and countries](https://research.youtube/how-it-works/), [Program conditions](https://research.youtube/policies/)

## Form guide

Fill the form for **one API client and one Cloud project**. The public version
supports several project numbers per client, which this pilot does not need.
Use the exact current choices in the owner's session if labels change.

| Section and fields | Hissiyat answer or owner input |
| --- | --- |
| **1 · Request type** | First audit for derived metrics. The public form offers an audit linked to additional quota and a keep-current-quota re-audit for invited applicants. Section 5 also offers default quota with no change. If the owner cannot select the first-audit route with no quota increase, ask API Services how to route an amendment-only application. Use the re-audit option only if requested by YouTube. |
| **2 · Applicant and organization** | Choose the actual claimant. An individual applicant supplies their legal name and follows the form's `self` instruction for the organization field. List Erciyes University as the academic affiliation. Apply on the university's behalf only with its authorization. Enter the real HTTPS primary website the form requests, contact address, country, category and organization type. Ask which website the form accepts for an individual without one. |
| **2 · Contacts** | Owner provides legal name, primary email, and any separate technical or business contacts. Use the same-contact option where accurate. |
| **3 · Work, users and funding** | Paste the use-case answer below. Choose **Researchers and Academics** and **Free service** for the proposed scope. Disclose real partner contacts or Content Owner/Ads IDs only if relevant. Trends approval itself establishes no YouTube partner relationship. |
| **4 · Client name and access** | Client name `Hissiyat`, with no YouTube branding in the name. Current public access is **No**. The form asks for a primary HTTPS URL that reviewers can use and a direct, publicly accessible HTTPS privacy-policy URL. A separate terms URL is shown as optional. A local address or a code repository is not evidence of reviewer access. Provide any login URL and review instructions if applicable. |
| **4 · Demo access** | The proposed local workflow uses no Google sign-in. If the confirmed review setup has a login, provide a working isolated sample-only demo account through the official form. For a client without a demo account, the form directs applicants to provide an end-to-end screencast link in section 6. Ask whether a real local fixture demonstration is acceptable for this prototype and whether it satisfies the access URL field. Keep project credentials and private research records out of reviewer materials. |
| **5 · Project, use case and OAuth** | Enter the numeric Cloud project number. Select **Analytics & Reporting** and describe the educational purpose in prose. If the owner selects additional categories, follow the evidence requirements they trigger. The planned public reads answer **No** to Google OAuth sign-in. Read the amendment and acknowledge it only when the owner agrees to it. |
| **5 · Endpoints and volume** | Select `youtube.commentThreads.list` and `youtube.comments.list` only. Use the volume category corresponding to the real estimate and choose **No change / Default quota** if available. The pilot proposes at most one run per day, with a ceiling of three calls and three shared units, including attempted calls that fail. Leave the separate search and upload quota boxes unselected. Answer any additional questions shown for the selected use case. |
| **5 · Evidence uploads** | The public form lists privacy-policy screenshots, a homepage screenshot showing the privacy link and YouTube attribution, and terms documentation as required. Analytics & Reporting adds dashboard or feature screenshots. Use genuine images of the actual review path, explicitly label any synthetic data, and follow the form's format and size rules. The optional terms **URL** in section 4 does not replace the required terms **attachment**. |
| **6 · Supporting materials** | Add the screencast when applicable. The form labels architecture and flow diagrams optional/recommended, while showing asterisks on their upload controls. Follow the live form's validation. It explicitly calls out additional working evidence for upload and internal-company cases. The public form does not list a video as mandatory for Analytics & Reporting by itself. Its general demo-account rule can still require one. |
| **7 · Attestations** | Owner reviews the cited policies, use-change obligations, truthfulness and submission data consents, plus the demo-account waiver when applicable. Only the owner can accept terms and submit. |

For images, the public form asks for readable 720p or higher captures, with the
browser address bar visible for web clients. It specifies JPEG or PNG for the
core screenshots, allows PDF for the terms attachment, and specifies one file
under 10 MB per upload. It also describes uploads as simulated in the public
form text. Verify the actual evidence controls in the owner's session.

The published audit form shows HTTPS URL fields. It does not specify separate
verified-domain ownership for this public-data, key-only plan. Google OAuth
branding verification applies if an OAuth flow later requires it. The reviewer
may still ask for more evidence. [Audit form](https://support.google.com/youtube/contact/yt_api_form), [OAuth branding requirements](https://support.google.com/cloud/answer/13464321)

## English answers for the owner to adapt

### Use case and current status

> Hissiyat is a non-commercial undergraduate Computer Engineering research
> prototype at Erciyes University. It is currently run locally. Its YouTube
> adapter has been tested only with fictional responses. I request a review of
> a pilot for a student researcher and supervisor to examine how users respond
> in public discussion under one designated video. The planned client would
> measure documented wording patterns and aggregate sentiment in the selected
> comments and replies, disclose the sample and abstain when evidence is weak.
> A local language model would receive only checked aggregate evidence. The
> independently computed findings would be labeled separately from YouTube
> data. This pilot requests the existing default quota.

### Access and request volume

> The proposed operator would select one public video and a fixed UTC interval
> before each run. The server would use one public video comment-thread page
> and at most two explicitly selected parent-comment reply pages, with up to
> 25 items per page and at most 25 normalized items in total. It would stop
> at the request cap or on an error, without automatic retries or further
> pagination. The sum is at most three shared units per run at the current
> documented costs. The pilot has no video search, Google sign-in, uploads,
> moderation actions or private data access.

Thread replies embedded in a thread may be incomplete. Select the video with
`commentThreads.list` and the parent with `comments.list`. Request plain text,
restrict to public video threads, and apply the date interval to published
comments locally. The two methods cost one shared unit per request. Each new
page costs another unit, and an invalid request still uses quota. Search has a
separate default bucket of 100 calls per day. Confirm the project's actual
limits in Cloud Console. [Threads](https://developers.google.com/youtube/data/reference/rest/v3/commentThreads/list), [Replies](https://developers.google.com/youtube/data/reference/rest/v3/comments/list), [Quota calculator](https://developers.google.com/youtube/data/determine_quota_cost)

### Data processing and privacy

> Today, Hissiyat has no YouTube connector in the application, and it collects
> or stores no real YouTube comment data. The planned pilot, subject to review,
> would request only the public video, comment and parent identifiers needed
> for scoped source links, publishing times, plain comment text and available
> eligibility fields. The backend would drop author and profile details,
> filter obviously sensitive or unsuitable material, keep the needed content
> in memory for one local run and discard it on completion or cancellation.
> The model would receive only checked aggregates. The pilot would neither send
> comment text to the browser or an external analysis service nor export it.
> It would avoid individual profiling, sensitive-trait inferences, location
> inference and identification across sources. Any proposed use of excerpts in
> a review screen or public report would be raised for a separate decision.

Before live use, finalize a published privacy policy and localized entry notice
with the real data controller or operator and contact route. Identify YouTube
API Services use, link Google's Privacy Policy, explain the fields, purpose,
recipient access and storage or sharing, and describe device storage, analytics
and ads where applicable. Require agreement before YouTube client features.
User terms must link and bind users to YouTube's terms. If later using
Authorized Data, also include the Google revocation link and contact details
required for that scope. Identify each YouTube-sourced item with compliant
branding and label app-derived metrics separately. Preserve timestamps and
state the observed population and sampling limits. [Developer Policies III.A, III.E.4 and III.F](https://developers.google.com/youtube/terms/developer-policies), [Google Privacy Policy](https://policies.google.com/privacy), [YouTube Terms](https://www.youtube.com/t/terms), [Branding Guidelines](https://developers.google.com/youtube/terms/branding-guidelines)

Draft terms sentence for the owner to review before publishing the authorized
feature: “By using Hissiyat's YouTube-enabled research features, you agree to
be bound by the [YouTube Terms of Service](https://www.youtube.com/t/terms).”
Use the processing answer above as the basis for the privacy disclosure after
filling in the owner, contact, effective date and actual operational details.

Provide a working deletion request channel before real processing. Identify
the affected run with the minimum information, end processing and remove any
stored copy or related pending output, and tell the requester the action only
affects Hissiyat. The policies require deletion as soon as possible and within
seven calendar days for covered requests about stored user data. The pilot
proposes no persistent comment storage. The default rule for limited storage
of public API data is deletion or refresh within 30 calendar days. Up to 36
months is an amendment allowance for eligible statistics or derived metrics
where approved. It does not change the base rule for raw comment text. Any later
retention needs an explicit scope and operational deletion/refresh tests.
[Developer Policies III.E.4](https://developers.google.com/youtube/terms/developer-policies), [Storage amendment](https://developers.google.com/youtube/terms/derived-metrics-policy#data_storage)

### Questions for the reviewer

1. Can the same reviewed project retain and publish de-identified aggregate
   study results in a thesis, university repository, presentation or paper?
   What source labels, minimum group sizes, dates and retention limits apply?
2. May an owner-only local review display excerpts beside links to the original
   comment or video? What additional conditions apply to excerpts in a public
   thesis or presentation? Confirm what is needed beyond attribution for text
   reuse and how to treat source edits or removals.
3. Does the accepted scope cover the proposed document-level wording counts,
   sentiment results and explanations from checked local aggregates? Would a
   later public dashboard require a new audit or approval? Which outputs may
   persist, and how should later removal requests affect them?
4. What access URL and reviewer evidence are accepted for a local prototype
   using only synthetic inputs before approval? Can a first audit for the
   derived-metrics amendment keep default quota on the current form?

## Owner checklist before sending

- Confirm who applies, their authority, the exact project number, contact and
  real URLs. Choose the public video and fixed UTC scope only for the later
  pilot. A separate approval covers the actual fetch.
- Confirm the reviewer path and first-audit quota choice if the form disallows
  the current local setup. Arrange a legitimate review URL, disclosure and
  terms documents, policy agreement and deletion handling, onscreen attribution,
  and real screenshots or a screencast as required.
- Check the final signed-in form, attach only the required review materials,
  and submit personally after confirming accuracy. Record YouTube's accepted
  scope before enabling real processing. A later public research interface or
  other expanded use must follow the applicable approval and privacy procedures.
