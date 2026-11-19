"""Single source of truth for public website copy and structured content.

Every feature, service, step, snapshot and FAQ answer in this module was
verified against the implementation before being written down:

* Features and workflows: ``core/models.py``, ``core/urls.py``,
  ``core/views.py``, ``core/services/`` and ``PROJECT_CONTEXT.md``.
* Feature entitlements and quotas: ``tenancy/feature_defaults.py``.
* SMS & guardian consent behaviour: ``core/services/sms.py``,
  ``core/services/guardian_decisions.py``, ``core/tasks.py``,
  ``core/models.py`` (``SMSDelivery``, ``SMSConfiguration``).

Nothing here may claim a capability the repository does not implement. Where a
policy is undecided the answer directs the visitor to contact Edensys rather
than inventing a commitment.

Templates render this content; they must never restate it. To change copy,
change it here.
"""

# ---------------------------------------------------------------------------
# Calls to action
# ---------------------------------------------------------------------------
PRIMARY_CTA_LABEL = "Request a Demo"
SECONDARY_CTA_LABEL = "Contact Us"
EXPLORE_CTA_LABEL = "Explore Features"
LOGIN_CTA_LABEL = "Login"

HEADLINE = "Smarter Boarding. Safer Students. Simpler School Operations."
SUBHEADLINE = (
    "Unify student records, CSSPS imports, double-decker bunk placement, "
    "offline-ready roll calls, two-way guardian exeat consent, QR gate "
    "control, visitor logs, ID cards, and 17 operational reports in one "
    "isolated boarding-management system."
)

PRODUCT_SUMMARY = (
    "A boarding-school management solution purpose-built for Ghanaian senior "
    "high schools."
)

# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------
NAV_LINKS = (
    {"label": "Features", "url_name": "website:features", "key": "features"},
    {"label": "Services", "url_name": "website:services", "key": "services"},
    {"label": "How it works", "url_name": "website:how_it_works", "key": "how_it_works"},
    {"label": "Pricing", "url_name": "website:pricing", "key": "pricing"},
    {"label": "FAQs", "url_name": "website:faq", "key": "faq"},
    {"label": "Contact", "url_name": "website:contact", "key": "contact"},
)

FOOTER_LINKS = (
    {"label": "Home", "url_name": "website:home"},
    {"label": "Features", "url_name": "website:features"},
    {"label": "Services", "url_name": "website:services"},
    {"label": "How it works", "url_name": "website:how_it_works"},
    {"label": "Pricing", "url_name": "website:pricing"},
    {"label": "FAQs", "url_name": "website:faq"},
    {"label": "Contact", "url_name": "website:contact"},
    {"label": "Privacy Policy", "url_name": "website:privacy"},
    {"label": "Terms of Service", "url_name": "website:terms"},
)

# ---------------------------------------------------------------------------
# The operational problems the product addresses
# ---------------------------------------------------------------------------
CHALLENGES = (
    {
        "title": "Student records scattered across paper and spreadsheets",
        "body": (
            "Admission numbers, BECE index numbers, houses, dormitories, bunk "
            "allocations and guardian contacts live in separate files. Finding "
            "one boarder's details can take longer than the decision itself."
        ),
    },
    {
        "title": "Roll call that nobody can reconcile afterwards",
        "body": (
            "A clipboard round is only useful if someone can later prove who "
            "was present, who was already out on an approved pass, and what "
            "happened to every unexcused absence."
        ),
    },
    {
        "title": "Exeats approved verbally with unverified parent consent",
        "body": (
            "Without a traceable approval and recorded guardian consent, a "
            "housemaster cannot prove who authorised a departure, whether the "
            "parent agreed, or when the student was due back."
        ),
    },
    {
        "title": "The gate cannot confirm who is allowed out — or who visited",
        "body": (
            "Security officers need to verify an approved pass in seconds, "
            "hand over shifts with an accurate off-campus manifest, and track "
            "visiting-day parents and vendors cleanly."
        ),
    },
    {
        "title": "Guardians only find out when something goes wrong",
        "body": (
            "Parents expect to confirm an exeat request directly, know when "
            "their child left campus and returned safely, and be alerted "
            "immediately if a return is overdue."
        ),
    },
    {
        "title": "Leadership reports assembled by hand at short notice",
        "body": (
            "Bed occupancy, unplaced boarders, exeat volumes, late returns and "
            "absence patterns are needed for management meetings and "
            "inspections without spending hours compiling spreadsheets."
        ),
    },
)

# ---------------------------------------------------------------------------
# Built for Ghanaian SHS realities — verified platform differentiators
# ---------------------------------------------------------------------------
SHS_REALITIES = (
    {
        "tag": "Bunk-aware housing",
        "title": "Double-decker bunk mapping built in",
        "body": (
            "Rooms map 1-based bed slots to physical double-decker bunks "
            "(Bed 1 · Upper, Bed 1 · Lower, or Single), with visual house bunk "
            "charts, vacant-bed assignment, and safe two-phase bed swaps."
        ),
    },
    {
        "tag": "Zero parent login",
        "title": "Two-way guardian consent via SMS or phone",
        "body": (
            "Guardians approve or decline exeats from a single-use SMS link on "
            "any phone—no app or password required—or housemasters log "
            "verified verbal telephone consent with call notes and officer audit."
        ),
    },
    {
        "tag": "Power-outage ready",
        "title": "Offline roll call & printable muster sheets",
        "body": (
            "Capture dorm attendance even when connectivity dips, or print A4 "
            "Roll-Call Muster Sheets and Gate Handover Manifests pre-marked "
            "with students on approved exeats so lights-out checks stay accurate."
        ),
    },
    {
        "tag": "Form 1 intake",
        "title": "CSSPS placement list import",
        "body": (
            "Import Form 1 cohorts directly from Excel or CSV using BECE index "
            "numbers, automatic admission-number generation, gender-compatible "
            "dormitory checks, and room-capacity protection."
        ),
    },
    {
        "tag": "Low-bandwidth PWA",
        "title": "Installable web app for phones & desktops",
        "body": (
            "Installs to Android and iOS home screens straight from the "
            "browser. Student portraits auto-compress to progressive JPEGs and "
            "cached thumbnails for fast loading on school networks."
        ),
    },
    {
        "tag": "Automated ops",
        "title": "Daily 05:30 boarding digest & offsite backups",
        "body": (
            "Housemasters and senior leadership receive a morning boarding "
            "summary every day, while every school's schema is backed up daily "
            "with checksum verification and offsite sync."
        ),
    },
)

# ---------------------------------------------------------------------------
# Benefits
# ---------------------------------------------------------------------------
BENEFITS = (
    {
        "title": "One authoritative record per student",
        "body": (
            "Programme, class, house, dormitory, room, upper/lower bunk, "
            "primary and secondary guardians, and portrait live in one profile."
        ),
    },
    {
        "title": "Server-enforced role scoping",
        "body": (
            "Administrators, Senior Housemasters, Housemasters, House Tutors, "
            "Gate Officers, Teachers and Medical staff each see only what "
            "belongs to their role and house—enforced on the server."
        ),
    },
    {
        "title": "Evidence rather than recollection",
        "body": (
            "Every exeat approval, guardian consent, emergency override, gate "
            "scan, roll-call entry, conduct correction and configuration change "
            "is timestamped and attributed."
        ),
    },
    {
        "title": "Guardians informed and involved",
        "body": (
            "Parents can confirm exeats via a one-tap SMS link and receive "
            "honest, tracked text messages at approval, cancellation, "
            "departure, safe return, and overdue alerts."
        ),
    },
    {
        "title": "17 reports ready for management",
        "body": (
            "Categorised operational reports with executive verdict banners, "
            "print-ready layouts, CSV exports, and scheduled email delivery."
        ),
    },
    {
        "title": "Designed for real Ghanaian SHS operations",
        "body": (
            "Built around academic years and terms, CSSPS intakes, daytime "
            "05:00–18:00 departure windows, double-decker bunks, and "
            "printable handover sheets."
        ),
    },
)

# ---------------------------------------------------------------------------
# Features — one entry per verified capability
# ---------------------------------------------------------------------------
FEATURES = (
    {
        "key": "student-records",
        "number": "01",
        "title": "Student records, CSSPS import & bunk placement",
        "summary": (
            "A guided 3-step student profile and double-decker bunk housing "
            "system inside your school's isolated database."
        ),
        "benefit": (
            "Staff stop juggling parallel spreadsheets, Form 1 CSSPS cohorts "
            "import cleanly, and every bed in every room is accounted for."
        ),
        "badge": "3-step wizard · CSSPS · Bunk charts",
        "points": (
            "Guided 3-step registration wizard (Identity & Bio, Academics & "
            "Cascading Placement, Guardians & Review) with instant portrait "
            "preview and automatic low-bandwidth compression.",
            "Live guardian phone recognition: entering a parent's phone "
            "surfaces existing siblings and lets staff link the guardian in "
            "one click without duplicate records.",
            "Strict cascading hierarchy (Programme → Class Group, House → "
            "Dormitory → Room → Bed) with double-decker bunk labels "
            "(Bed 1 · Upper, Bed 1 · Lower, Single).",
            "Visual House Bunk Charts with direct vacant-bed assignment, "
            "one-step bulk room + auto-bunk allocation, and safe two-phase "
            "bed swapping.",
            "Bulk roster & Ghanaian CSSPS placement import from Excel (.xlsx) "
            "or CSV (up to 10 MB / 2,000 rows) supporting BECE index numbers "
            "and optional auto-admission generation.",
            "Atomic import validation refuses duplicate admission/index "
            "numbers, gender-incompatible dormitories, and room-capacity "
            "overflows—never silently overwriting existing students.",
        ),
    },
    {
        "key": "roll-call",
        "number": "02",
        "title": "Boarding roll calls, offline capture & muster sheets",
        "summary": (
            "Structured dorm attendance with offline resilience, gate sync, "
            "and printable power-outage muster sheets."
        ),
        "benefit": (
            "Absences are recorded against a named session, students on "
            "approved exeats are never falsely chased, and every absence has "
            "a clear follow-up path."
        ),
        "badge": "Offline-ready · Printable A4 muster",
        "points": (
            "Sessions open for a house or assigned dormitory with every "
            "boarder starting unmarked and real-time present/absent/exeat "
            "counts.",
            "Students with a recorded gate departure are marked On Exeat "
            "automatically so night roll calls stay synchronized with the gate.",
            "Browser offline queue lets staff continue marking attendance "
            "through temporary Wi-Fi drops and sync once reconnected.",
            "Printable A4 Roll-Call Muster Sheet grouped by dormitory and "
            "room for power outages (dumsor) and physical lights-out rounds, "
            "pre-highlighting boarders on active approved exeats.",
            "Unfinished sessions expire automatically after one hour; "
            "unexcused absences enter a follow-up queue that can record "
            "resolutions or escalate directly into conduct records.",
            "House-scoped roll-call correction review and conflict flagging "
            "whenever a roll call disagrees with a gate movement.",
        ),
    },
    {
        "key": "exeat",
        "number": "03",
        "title": "Exeat approvals, guardian consent & policy control",
        "summary": (
            "End-to-end exeat governance from request and guardian consent "
            "through daytime policy enforcement and reconciliation."
        ),
        "benefit": (
            "Schools gain verifiable parent consent without forcing parents "
            "to create accounts, plus audited controls for after-hours "
            "emergencies."
        ),
        "badge": "Two-way SMS & phone consent · 24h override review",
        "points": (
            "Numbered exeat passes per academic term carrying category, "
            "reason, destination, and expected departure/return windows.",
            "Online Guardian Consent: parents receive a single-use, expiring "
            "SMS link to approve or decline from their phone with no login "
            "required.",
            "Verbal Phone-Call Consent: housemasters and senior staff can log "
            "verified telephone consent with mandatory call notes and an "
            "officer audit snapshot, invalidating the online link.",
            "Exeat Approvals Hub scoped by house or school, supporting bulk "
            "approval, inline rejection remarks, consent link reissuance, "
            "and pre-departure cancellation notices.",
            "Daytime departure window (05:00–18:00) enforced automatically; "
            "Emergency and Medical passes support audited overrides that "
            "enter a mandatory 24-hour senior post-hoc review queue.",
            "Missing-gate-scan reconciliation records an explicit outcome and "
            "reason, while overdue returns automatically raise staff alerts "
            "and guardian reminders.",
        ),
    },
    {
        "key": "gate",
        "number": "04",
        "title": "Gate QR terminal, movement logs & visitor register",
        "summary": (
            "Dedicated security-gate interface for QR pass verification, "
            "student transit logging, and visiting-day visitor control."
        ),
        "benefit": (
            "Gate officers verify passes in seconds, hand over shifts with "
            "printed off-campus manifests, and keep a digital visitor logbook."
        ),
        "badge": "QR scanner · Visitor register · Shift manifest",
        "points": (
            "Built-in camera QR code scanner and fast pass lookup displaying "
            "student portrait, approval status, and guardian consent badge.",
            "One-tap actual departure and actual return logging that feeds "
            "directly into evening roll calls and overdue tracking.",
            "Printable A4 landscape Gate Transit & Movement Handover Sheet "
            "listing every student currently off-campus and approved passes "
            "awaiting departure for guard shift changes.",
            "Gate Visitor Register & Visiting-Day Entry/Exit Log recording "
            "visitor name, phone, Ghana Card ID, relationship, student/host "
            "visited, badge number, and gate post.",
            "One-click visitor checkout, bulk checkout, and persistent "
            "Overnight / Overstay badges across day boundaries with a "
            "printable physical logbook.",
            "Movements past expected return automatically surface in the "
            "overdue monitor and trigger late-return incident follow-up.",
        ),
    },
    {
        "key": "id-cards",
        "number": "05",
        "title": "Student ID cards with privacy-preserving QR codes",
        "summary": (
            "Printable dual-sided CR80 student cards generated in bulk with "
            "unguessable verification codes."
        ),
        "benefit": (
            "Anyone scanning a card in public can confirm whether a movement "
            "is authorised without a single piece of student PII being exposed."
        ),
        "badge": "CR80 bulk export · Zero-PII public check",
        "points": (
            "CR80 dual-sided card layout with student portrait, school crest, "
            "and QR code exported in bulk so an entire cohort prints from one "
            "job.",
            "Each QR code embeds a random, unguessable token—never the "
            "student's name or admission number.",
            "The public verification page confirms only whether an approved "
            "movement is active and departed. It never reveals name, photo, "
            "admission number, or destination.",
            "Verification pages carry strict noindex headers so search "
            "engines never crawl or cache student pass checks.",
            "Lost or damaged cards can be invalidated immediately and "
            "reissued with a fresh rotated token.",
            "Includes a built-in movement-concern reporting form so a member "
            "of the public can flag a suspicion straight to boarding staff.",
        ),
    },
    {
        "key": "sms",
        "number": "06",
        "title": "Parent & guardian SMS notifications",
        "summary": (
            "Automated, tracked text messages across every milestone of the "
            "exeat lifecycle with secondary guardian fallback."
        ),
        "benefit": (
            "Guardians stay informed from request through safe return, and "
            "schools see the honest delivery status of every message."
        ),
        "badge": "Secondary fallback · Honest delivery trace",
        "points": (
            "Lifecycle SMS events: request received (with online consent "
            "link), approved, rejected, cancelled, left campus, safe return, "
            "and daily overdue reminders.",
            "Secondary guardian fallback automatically routes alerts and "
            "active consent links when the primary number cannot be reached.",
            "Queued background dispatch with automatic retries prevents "
            "temporary provider outages from dropping messages or slowing "
            "down staff actions.",
            "Honest delivery tracking displays real status (queued, sent, "
            "delivered, failed with provider error) directly on each exeat.",
            "Dual-switch protection: SMS starts off by default and requires "
            "both a subscription entitlement and the school's own toggle.",
            "Monthly SMS quota monitoring with automated low-quota alerts "
            "and a full SMS usage audit report.",
        ),
    },
    {
        "key": "reports",
        "number": "07",
        "title": "17 operational reports & daily boarding digest",
        "summary": (
            "Categorised institutional intelligence across five domains with "
            "executive verdicts, scheduled emails, and morning digests."
        ),
        "benefit": (
            "Headmasters and senior housemasters walk into meetings and "
            "inspections with instant, print-ready answers—never manual tallies."
        ),
        "badge": "17 reports · 5 categories · 05:30 daily digest",
        "points": (
            "17 operational reports organised into 5 categories: Housing & "
            "Beds, Roll Call & Attendance, Exeats & Movement, Conduct & "
            "Welfare, and Staff & System Hygiene.",
            "Executive verdict banners at the top of every report summarise "
            "the key takeaway before staff inspect the underlying tables.",
            "Boarding KPIs, occupancy and demographic breakdowns across "
            "houses, dormitories, rooms, and academic programmes.",
            "Print-friendly institutional layouts and sanitized CSV exports "
            "(with formula-injection protection) for further analysis.",
            "Automated Daily Morning Boarding Digest (05:30) notifying "
            "housemasters (house-scoped) and senior staff (school-wide) of "
            "off-campus, overdue, pending, and unplaced counts.",
            "Scheduled report email delivery plus a full Configuration Audit "
            "Trail showing who changed any school setting and when.",
        ),
    },
    {
        "key": "conduct",
        "number": "08",
        "title": "Conduct, late-return incidents & dispute resolution",
        "summary": (
            "Structured disciplinary logging, late-return case resolution, "
            "dispute tracking, and teacher quick lookup."
        ),
        "benefit": (
            "Schools maintain a consistent, defensible pastoral record with "
            "attributed corrections instead of informal notes."
        ),
        "badge": "Late returns · Disputes · Teacher lookup",
        "points": (
            "Disciplinary records with configurable conduct categories, "
            "severity levels, action taken, and term vs. all-time filtering.",
            "Incidents can be raised directly from an unresolved roll-call "
            "absence or logged by teaching staff via Teacher Quick Lookup.",
            "Dedicated Late-Return Incident resolution workflow tied directly "
            "to overdue gate movements.",
            "Dispute Cases queue with interactive status filtering (All, "
            "Open, Under review, Resolved) for contesting attendance or "
            "movement flags.",
            "Original entries are preserved: corrections are timestamped and "
            "attributed rather than silently overwritten or deleted.",
            "Critical incidents trigger immediate notifications for the staff "
            "responsible for student conduct.",
        ),
    },
)

# ---------------------------------------------------------------------------
# Services — proposed offerings, awaiting confirmation
# ---------------------------------------------------------------------------
SERVICES_INTRO = (
    "The following support is what Eden Creative Systems expects to provide "
    "around the product. These are the areas of assistance we discuss with "
    "each school; the exact scope, schedule and any cost are agreed in writing "
    "before work begins."
)

SERVICES_PROVISIONAL_NOTE = (
    "Service scope is confirmed per school. Nothing on this page should be "
    "read as a service-level commitment, a guaranteed response time, or a "
    "promise of on-site attendance."
)

SERVICES = (
    {
        "number": "01",
        "title": "System demonstration and school consultation",
        "body": (
            "A walkthrough of the boarding workflows against your own "
            "processes: how exeats and guardian consent are handled, how roll "
            "call is run, and which staff need which role."
        ),
    },
    {
        "number": "02",
        "title": "Initial school configuration and onboarding",
        "body": (
            "Setting up your school's own isolated environment: academic year "
            "and terms, houses, dormitories, rooms and bunk capacities, and "
            "staff accounts with role-scoped permissions."
        ),
    },
    {
        "number": "03",
        "title": "Assistance preparing student and CSSPS roster data",
        "body": (
            "Support preparing your existing student list or CSSPS placement "
            "sheet so that student records, guardian contacts and dormitory "
            "assignments import cleanly on the first attempt."
        ),
    },
    {
        "number": "04",
        "title": "Staff orientation",
        "body": (
            "Practical orientation for the staff who use the system day to "
            "day — administrators, senior housemasters, housemasters, house "
            "tutors, gate officers and teachers — focused on each role's own "
            "workflow."
        ),
    },
    {
        "number": "05",
        "title": "Subscription and account support",
        "body": (
            "Managing your school's account: onboarding new staff as duties "
            "change, reviewing usage against your plan, and answering "
            "questions about your subscription."
        ),
    },
    {
        "number": "06",
        "title": "Technical assistance",
        "body": (
            "Support when something is not behaving as expected, including "
            "access to the school's environment with a time-limited, logged "
            "grant where that is necessary to investigate."
        ),
    },
    {
        "number": "07",
        "title": "SMS configuration and guardian-consent guidance",
        "body": (
            "Assistance setting up guardian SMS notifications and online "
            "consent links, plus practical guidance on message volume so "
            "monthly quota is used deliberately."
        ),
    },
)

# ---------------------------------------------------------------------------
# How it works
# ---------------------------------------------------------------------------
STEPS = (
    {
        "number": "1",
        "title": "Discuss the school's requirements",
        "body": (
            "We walk through how your boarding house actually runs — roll call, "
            "exeat approval, guardian consent, gate control and visiting days "
            "— and confirm which roles need access."
        ),
    },
    {
        "number": "2",
        "title": "Configure the school and authorised users",
        "body": (
            "Your school gets its own isolated environment and verified "
            "domain. Academic year and terms, houses, dormitories, rooms, "
            "exeat categories, and role-scoped staff accounts are set up first."
        ),
    },
    {
        "number": "3",
        "title": "Organise student and dormitory records",
        "body": (
            "Student rosters or CSSPS placement sheets are imported in bulk "
            "— or entered via the 3-step wizard — then boarders are placed "
            "into rooms and double-decker bunks."
        ),
    },
    {
        "number": "4",
        "title": "Begin using the boarding workflows",
        "body": (
            "Roll calls, printable muster sheets, exeat approvals, guardian "
            "SMS consent, QR gate control, visitor logs and reports are "
            "switched on as your staff are ready."
        ),
    },
)

# ---------------------------------------------------------------------------
# Frequently asked questions
# ---------------------------------------------------------------------------
FAQS = (
    {
        "question": "What exactly is the SHS Boarding & Dorm Management System?",
        "answer": (
            "It is a boarding-management system for senior high schools, "
            "developed and owned by Eden Creative Systems. It keeps student "
            "records, double-decker bunk placement, roll calls, exeat "
            "approvals, two-way guardian consent, QR gate movements, visitor "
            "logs, student ID cards, conduct records and 17 operational "
            "reports in one place. It is operated by school staff — "
            "administrators, senior housemasters, housemasters, house tutors, "
            "gate officers, teachers and medical staff — with no student or "
            "parent accounts to manage."
        ),
    },
    {
        "question": "Is this a website or an installed program?",
        "answer": (
            "It is a Progressive Web App (PWA). Staff use it in any browser "
            "on a computer or phone and can install it directly onto an "
            "Android or iOS home screen without an app store. Nothing is "
            "installed on school servers, and hosting, updates and backups "
            "are managed on your behalf."
        ),
    },
    {
        "question": "Can one school see another school's students?",
        "answer": (
            "No. Each school is provisioned into its own isolated PostgreSQL "
            "database schema, and a request is only ever served against the "
            "school whose verified domain it arrived on. An unregistered "
            "hostname is rejected outright rather than falling through to "
            "another school's data. Within a school, housemasters and house "
            "tutors are further restricted to their own house and dormitories."
        ),
    },
    {
        "question": "How are student records, CSSPS intakes and bunks handled?",
        "answer": (
            "Each boarder has one profile holding admission and BECE index "
            "numbers, programme, class, house, dormitory, room, double-decker "
            "bunk slot (Upper, Lower or Single), primary and secondary "
            "guardians, and an automatically compressed portrait. Records can "
            "be added through a 3-step wizard with live sibling/guardian "
            "recognition, or imported in bulk from Excel/CSV including "
            "Ghanaian CSSPS placement lists. The import validates everything "
            "before writing and never silently overwrites an existing student."
        ),
    },
    {
        "question": "How does roll call work — including during power outages (dumsor)?",
        "answer": (
            "A housemaster or house tutor opens a session for a house or "
            "dormitory. Students with a recorded gate departure are marked On "
            "Exeat automatically so they are never falsely chased. Browser "
            "offline queuing handles temporary Wi-Fi drops, and for power "
            "outages or physical lights-out rounds staff can print an A4 "
            "Roll-Call Muster Sheet pre-highlighted with active approved "
            "exeats. Unfinished sessions expire after one hour, and unexcused "
            "absences route into a follow-up queue."
        ),
    },
    {
        "question": "How do exeats and guardian consent work without parent logins?",
        "answer": (
            "When an exeat is requested, the guardian can receive an SMS with "
            "a single-use, expiring consent link to approve or decline from "
            "their phone — no account or password required. If a guardian "
            "calls or cannot open the link, an authorised housemaster or "
            "senior staff member can record verified verbal telephone consent "
            "with call notes and an officer audit snapshot. Standard "
            "departures follow the 05:00–18:00 daytime window, while "
            "Emergency and Medical overrides enter a 24-hour senior review "
            "queue."
        ),
    },
    {
        "question": "What happens at the school gate and on visiting days?",
        "answer": (
            "Gate officers use a dedicated terminal with a built-in QR camera "
            "scanner to verify an approved pass, check guardian consent, and "
            "log actual departure and return times — feeding directly into "
            "roll call and overdue tracking. For guard shift changes, the "
            "gate prints an A4 landscape transit handover sheet. On visiting "
            "days, the Gate Visitor Register logs parents and vendors with "
            "Ghana Card ID, badge number, host/student visited, one-click "
            "checkout, and overnight/overstay alerts."
        ),
    },
    {
        "question": "What does scanning a student ID card actually reveal?",
        "answer": (
            "Only whether an approved movement is currently active and whether "
            "a departure has been logged. It never displays the student's "
            "name, photograph, admission number, or destination. The QR code "
            "is a random unique token that can be invalidated and rotated "
            "immediately if a card is lost, and the public page lets anyone "
            "report a movement concern directly to staff."
        ),
    },
    {
        "question": "How do guardian text messages work, and what do they cost?",
        "answer": (
            "Messages are sent automatically as an exeat progresses: request "
            "received (with consent link), approved, rejected, cancelled, "
            "left campus, safe return, and daily reminders while overdue, "
            "with automatic fallback to the secondary guardian when needed. "
            "Every message shows its honest delivery state (queued, sent, "
            "delivered or failed). SMS is charged separately per message "
            "sent, starts switched off by default, and requires both a "
            "subscription entitlement and the school's own toggle."
        ),
    },
    {
        "question": "How much does the system cost?",
        "answer": (
            "Pricing depends on the size of your boarding house and the "
            "features you need, combining a termly subscription with a "
            "per-student element. We are finalising the published price list; "
            "until it is approved, we will give you exact figures for your "
            "school when you contact us or request a demonstration. Cloud "
            "hosting is provided as part of the service, and text messages "
            "are charged separately."
        ),
    },
    {
        "question": "How long does onboarding take?",
        "answer": (
            "It depends mostly on how ready your roster is. Your school's "
            "environment, terms, houses, dormitories and rooms are configured "
            "first; then student rosters or CSSPS lists are imported; then "
            "workflows are switched on as staff are ready. We agree a "
            "realistic rollout sequence with you during the demonstration "
            "rather than quoting a fixed period up front."
        ),
    },
    {
        "question": "Will our staff be trained?",
        "answer": (
            "Orientation for the staff who will use the system is part of the "
            "onboarding discussion. The exact scope of orientation and any "
            "associated cost are confirmed in writing with your school. We do "
            "not publish a general training commitment, because it is agreed "
            "per school."
        ),
    },
    {
        "question": "What support is available after we go live?",
        "answer": (
            "Ongoing account and technical assistance is provided. Where a "
            "problem needs access to your school's environment, support "
            "access is granted explicitly, is time-limited, and the reason is "
            "logged. Specific response times and support levels are agreed "
            "with your school and are not published here."
        ),
    },
    {
        "question": "How do we see the system before committing?",
        "answer": (
            "Request a demonstration using the form on this site, or call or "
            "message us on the number in the contact section. We will walk "
            "through the live boarding workflows with you and answer "
            "questions about your specific setup."
        ),
    },
    {
        "question": "Who owns the system, and is it linked to a particular school?",
        "answer": (
            "The system is developed and owned by Eden Creative Systems "
            "(Edensys). It is in active pilot use with a senior high school, "
            "which does not own the product and whose name is not used as a "
            "commercial endorsement."
        ),
    },
)

# ---------------------------------------------------------------------------
# Privacy and trust statements — every claim below is verifiable in source
# ---------------------------------------------------------------------------
TRUST_FACTS = (
    {
        "title": "Each school's data is isolated",
        "body": (
            "Every school is provisioned into its own PostgreSQL schema. A "
            "request is served only against the school whose verified domain "
            "it arrived on, and an unregistered hostname is rejected rather "
            "than resolved to any school's data."
        ),
    },
    {
        "title": "Permissions are enforced on the server",
        "body": (
            "Role restrictions are applied in the application itself, not "
            "merely hidden in the interface. A housemaster's access to "
            "student records, approvals, roll calls and corrections is "
            "strictly limited to their own house."
        ),
    },
    {
        "title": "Student photographs are protected & private",
        "body": (
            "Portraits are stored outside the public web directory, served "
            "with strict no-store privacy headers only to authenticated "
            "staff, and never exposed on public QR verification pages."
        ),
    },
    {
        "title": "Short-lived sessions & signed password resets",
        "body": (
            "Staff sessions expire after 30 minutes of inactivity and end "
            "when the browser closes. Password resets use cryptographically "
            "signed, single-use links that expire automatically after 24 hours."
        ),
    },
    {
        "title": "Abuse is rate limited",
        "body": (
            "Sign-in attempts, public forms and verification endpoints are "
            "rate limited by client address, and forms are protected against "
            "cross-site request forgery."
        ),
    },
    {
        "title": "Privileged changes are logged",
        "body": (
            "Configuration edits, staff account changes, guardian phone "
            "consent records, emergency overrides and disciplinary "
            "corrections are recorded with the user responsible and timestamp."
        ),
    },
    {
        "title": "Daily checksum-verified offsite backups",
        "body": (
            "School schemas are backed up daily with SHA checksums and synced "
            "offsite. Restores verify archive integrity before writing and "
            "never drop or overwrite an existing database."
        ),
    },
    {
        "title": "Transport is encrypted",
        "body": (
            "In production the service runs over HTTPS only with HTTP/2, "
            "HSTS, secure session and CSRF cookies, and a restrictive Content "
            "Security Policy."
        ),
    },
)

TRUST_LIMITS = (
    "No system can guarantee absolute security, and this one does not claim "
    "to. Eden Creative Systems makes no claim of formal certification against "
    "any security or privacy standard, and publishes no availability "
    "guarantee. Your school remains responsible for the accuracy of the "
    "records it holds and for deciding who on its staff should have access."
)

# ---------------------------------------------------------------------------
# Authentic product preview & multi-screen workspace snapshots
# ---------------------------------------------------------------------------
# Styled directly after the real dark-navy application UI (`templates/base.html`,
# `house_bunk_chart.html`, `approvals_hub.html`, `gate_dashboard.html`,
# `reports/dashboard.html`). All names, references, and numbers are synthetic
# examples — no real student record or school identity appears anywhere here.
PRODUCT_PREVIEW = {
    "disclaimer": (
        "Authentic interface preview modeled on the live application. All "
        "student initials, house names, pass references and counts shown are "
        "synthetic examples."
    ),
    "school_label": "Demo Senior High School",
    "term_label": "2026/27 · Term 1",
    "sidebar_nav": (
        {"label": "Dashboard", "active": False},
        {"label": "Houses & Dorms", "active": True, "badge": "4"},
        {"label": "Student Registry", "active": False},
        {"label": "Exeats & Movement", "active": False, "badge": "3"},
        {"label": "Roll Call", "active": False},
        {"label": "Gate Terminal", "active": False},
        {"label": "Conduct", "active": False},
        {"label": "Reports (17)", "active": False},
    ),
    "roll_call": {
        "title": "Evening Roll Call · Lights-Out",
        "meta": "House 2 (Unity) · Boys' Block B · Offline queue ready",
        "stats": (
            {"label": "Present", "value": "184", "tone": "green"},
            {"label": "On Exeat", "value": "6", "tone": "blue"},
            {"label": "Absent", "value": "2", "tone": "amber"},
        ),
        "rows": (
            {"name": "K. Mensah", "room": "B-12 · Bed 1 Upper", "status": "Present", "tone": "green"},
            {"name": "E. Boateng", "room": "B-12 · Bed 1 Lower", "status": "Present", "tone": "green"},
            {"name": "Y. Osei", "room": "B-12 · Bed 2 Upper", "status": "On Exeat (Gate)", "tone": "blue"},
            {"name": "D. Appiah", "room": "B-12 · Bed 2 Lower", "status": "Absent · Follow-up", "tone": "amber"},
        ),
    },
    "exeat": {
        "title": "Exeat Approvals Hub",
        "meta": "House 2 Queue · Guardian consent verified",
        "rows": (
            {
                "reference": "EX-2026-0418",
                "detail": "Medical · District Hospital · Online consent: Approved",
                "window": "Out 10:30 · Back 16:00 (Daytime)",
                "status": "Ready to approve",
                "tone": "amber",
            },
            {
                "reference": "EX-2026-0417",
                "detail": "Family · Home visit · Phone consent logged",
                "window": "Out 08:00 · Back 17:30",
                "status": "Approved",
                "tone": "green",
            },
            {
                "reference": "EX-2026-0416",
                "detail": "Emergency · Night override · 24h senior review",
                "window": "Expected back 15:00",
                "status": "Overdue",
                "tone": "red",
            },
        ),
    },
    "notifications": (
        "SMS delivered — Consent link sent to primary guardian",
        "Online consent recorded — Approved by guardian (no login)",
        "SMS delivered — Gate departure logged at Main Gate",
        "SMS delivered — Safe return confirmed at 15:42",
        "SMS queued — Overdue reminder (secondary guardian fallback)",
    ),
    "workspace_tabs": (
        {
            "id": "bunk-chart",
            "label": "Bunk Chart & Placement",
            "eyebrow": "Houses & Dorms › House 2 › Bunk Chart",
            "title": "Room B-12 · Double-Decker Bunk Allocation",
            "subtitle": (
                "Cascading House → Dormitory → Room → Bed placement with "
                "one-click vacant bed assignment and safe bed swapping."
            ),
            "metrics": (
                {"label": "Capacity", "value": "6 / 8 beds"},
                {"label": "Vacant", "value": "2 bunks"},
                {"label": "Unplaced in House", "value": "4 boarders"},
            ),
            "bunks": (
                {
                    "bunk": "Bunk 1",
                    "upper_label": "Bed 1 · Upper",
                    "upper_student": "K. Mensah · Form 2 Science",
                    "upper_state": "occupied",
                    "lower_label": "Bed 1 · Lower",
                    "lower_student": "E. Boateng · Form 2 Science",
                    "lower_state": "occupied",
                },
                {
                    "bunk": "Bunk 2",
                    "upper_label": "Bed 2 · Upper",
                    "upper_student": "Y. Osei · Form 3 General Arts",
                    "upper_state": "exeat",
                    "lower_label": "Bed 2 · Lower",
                    "lower_student": "Vacant · Assign unplaced boarder",
                    "lower_state": "vacant",
                },
                {
                    "bunk": "Bunk 3",
                    "upper_label": "Bed 3 · Upper",
                    "upper_student": "S. Owusu · Form 1 Visual Arts",
                    "upper_state": "occupied",
                    "lower_label": "Bed 3 · Lower",
                    "lower_student": "Vacant · Assign unplaced boarder",
                    "lower_state": "vacant",
                },
            ),
            "footnote": "Supports bulk room + automatic sequential bunk allocation and Form 1 CSSPS imports.",
        },
        {
            "id": "guardian-consent",
            "label": "Exeats & Guardian Consent",
            "eyebrow": "Exeats & Movement › Approvals Hub",
            "title": "Two-Way Guardian Consent & Policy Checks",
            "subtitle": (
                "Parents confirm requests via a single-use SMS link without "
                "creating an account, or staff log verified phone consent."
            ),
            "metrics": (
                {"label": "Pending", "value": "3 passes"},
                {"label": "Daytime Window", "value": "05:00 – 18:00"},
                {"label": "24h Override Review", "value": "1 item"},
            ),
            "passes": (
                {
                    "ref": "EX-2026-0418",
                    "student": "A. Frimpong · Form 3 Business",
                    "category": "Medical · District Hospital",
                    "consent": "Online SMS consent: Approved (10:12)",
                    "consent_tone": "green",
                    "status": "Ready for bulk approve",
                    "status_tone": "blue",
                },
                {
                    "ref": "EX-2026-0419",
                    "student": "M. Adjei · Form 2 Home Economics",
                    "category": "Family · Bereavement",
                    "consent": "Phone consent logged · Call notes attached",
                    "consent_tone": "amber",
                    "status": "Approved · Awaiting gate",
                    "status_tone": "green",
                },
                {
                    "ref": "EX-2026-0420",
                    "student": "K. Darko · Form 1 Agriculture",
                    "category": "Emergency · Night clinic referral",
                    "consent": "Audited override · Secondary SMS sent",
                    "consent_tone": "red",
                    "status": "24h senior review",
                    "status_tone": "red",
                },
            ),
            "footnote": "Honest SMS delivery trace shows queued, sent, delivered, or failed state per pass.",
        },
        {
            "id": "gate-visitors",
            "label": "Gate QR & Visitor Log",
            "eyebrow": "Operations › Gate Terminal & Visitor Register",
            "title": "Pass Verification & Visiting-Day Control",
            "subtitle": (
                "Camera QR scan confirms approved passes in seconds while "
                "the visitor logbook tracks parents, vendors, and badges."
            ),
            "metrics": (
                {"label": "Off Campus Now", "value": "6 boarders"},
                {"label": "Visitors On Site", "value": "14 active"},
                {"label": "Overstay Flags", "value": "0"},
            ),
            "gate_card": {
                "pass_ref": "EX-2026-0417 · QR Verified",
                "student": "Y. Osei · House 2 · Room B-12",
                "consent": "Guardian consent verified · Daytime window valid",
                "action": "Departure logged 08:14 · Main Gate",
            },
            "visitors": (
                {
                    "name": "G. Mensah (Parent)",
                    "detail": "Ghana Card verified · Visiting K. Mensah",
                    "badge": "Badge #V-14",
                    "status": "On Campus",
                    "tone": "green",
                },
                {
                    "name": "R. Tetteh (Supplier)",
                    "detail": "Main Gate · Kitchen provisions delivery",
                    "badge": "Badge #V-09",
                    "status": "Checked Out 11:20",
                    "tone": "slate",
                },
            ),
            "footnote": "Includes printable A4 Gate Transit Handover Sheet for security guard shift changes.",
        },
        {
            "id": "reports-digest",
            "label": "17 Reports & Digest",
            "eyebrow": "Reports › Categorised Institutional Directory",
            "title": "Executive Verdicts & Daily 05:30 Digest",
            "subtitle": (
                "17 operational reports across 5 categories with print-ready "
                "views, CSV exports, and automated morning briefings."
            ),
            "categories": (
                "Housing & Beds",
                "Roll Call & Attendance",
                "Exeats & Movement",
                "Conduct & Welfare",
                "Staff & System Hygiene",
            ),
            "verdict": (
                "96.4% bed utilisation across 6 houses · 4 unplaced boarders "
                "flagged for House 2 · 0 unresolved overnight gate mismatches."
            ),
            "digest_items": (
                {"label": "Total active boarders", "value": "1,420"},
                {"label": "Physically off-campus", "value": "6"},
                {"label": "Overdue returns", "value": "1"},
                {"label": "Open roll-call follow-ups", "value": "2"},
            ),
            "footnote": "Scheduled report emails and daily 05:30 digests run automatically without manual spreadsheets.",
        },
    ),
}

# ---------------------------------------------------------------------------
# Verified absences
# ---------------------------------------------------------------------------
# Each entry was checked against the codebase. Publishing what the system does
# *not* do prevents a school from buying on an assumption. Nothing here should
# be removed without first implementing the capability.
NOT_INCLUDED = (
    "No parent, guardian or student login — staff operate the system, while "
    "guardians confirm exeats via single-use SMS links.",
    "No academic grading, examination results or class timetables.",
    "No school fees, billing or payment collection from parents.",
    "No library, catering, clinical medical-chart or payroll records.",
    "No transport, vehicle or GPS tracking.",
    "No biometric or fingerprint capture — roll call is entered by staff "
    "(with printable muster sheets for power outages).",
    "No separate App Store or Play Store binary — installs directly from the "
    "browser as a lightweight Progressive Web App (PWA).",
    "No two-factor authentication or third-party single sign-on.",
    "No online card checkout — school enquiries are followed up directly by "
    "Edensys.",
)

# ---------------------------------------------------------------------------
# Rollout detail for the "How it works" page
# ---------------------------------------------------------------------------
ROLLOUT_PREPARATION = (
    {
        "title": "Your school's boarding structure",
        "body": (
            "The houses, dormitories, rooms and bunk capacities boarders are "
            "assigned to, plus the academic year and terms you operate."
        ),
    },
    {
        "title": "Which staff need access",
        "body": (
            "The administrators, senior housemasters, housemasters, house "
            "tutors, gate officers and teachers who will use the system, so "
            "permissions match your hierarchy from day one."
        ),
    },
    {
        "title": "Your student roster or CSSPS list",
        "body": (
            "Admission or BECE index numbers, names, gender, programmes, "
            "classes, and guardian contacts. A rough Excel or CSV sheet is "
            "enough to start — the import validates every row before writing."
        ),
    },
    {
        "title": "Your exeat & gate rules",
        "body": (
            "Who may approve passes, whether guardian SMS consent is required "
            "per category, and what the gate should verify before releasing a "
            "student."
        ),
    },
)

ROLLOUT_NOTES = (
    {
        "title": "Records are checked before they are imported",
        "body": (
            "A roster or CSSPS import either succeeds completely or changes "
            "nothing. Duplicate admission or BECE index numbers reject the "
            "upload, a boarding student must resolve to a gender-compatible "
            "dormitory, and room capacities are never exceeded."
        ),
    },
    {
        "title": "Features are switched on as you are ready",
        "body": (
            "A school does not have to adopt everything on day one. Housing "
            "and bunk charts, roll call, exeats, guardian consent, gate "
            "scanning, visitor logs and reports can roll out in stages."
        ),
    },
    {
        "title": "Text messaging starts switched off",
        "body": (
            "Guardian SMS requires both a subscription entitlement and the "
            "school's own configuration toggle. A school that is not ready for "
            "messaging incurs no message charges."
        ),
    },
    {
        "title": "Installable on phones with nothing to maintain",
        "body": (
            "Staff use the system in a browser or pin it to their phone's "
            "home screen as a PWA. There is no server for the school to "
            "maintain and no local database left on school computers."
        ),
    },
)

# ---------------------------------------------------------------------------
# Contact page
# ---------------------------------------------------------------------------
CONTACT_INTRO = (
    "The quickest way to reach us is by phone, WhatsApp or email. If you would "
    "rather we come back to you with times, use the demonstration request form "
    "and we will follow up."
)

CONTACT_RESPONSE_NOTE = (
    "We aim to respond to enquiries as promptly as we can. We do not publish a "
    "guaranteed response time, and we would rather be straight about that than "
    "promise one we cannot keep."
)

CONTACT_HELPFUL = (
    "Your school's name and where in Ghana you are.",
    "Whether you are asking about boarding placement, roll call, exeats, "
    "guardian consent, gate control or operational reports.",
    "Roughly how many boarding students you have, if you are asking about cost.",
    "Who at the school would join a demonstration, and their role.",
)

# ---------------------------------------------------------------------------
# Page metadata
# ---------------------------------------------------------------------------
PAGE_META = {
    "home": {
        "title": "Boarding & Dorm Management for Senior High Schools",
        "description": (
            "Organise student records, CSSPS imports, double-decker bunk "
            "placement, offline-ready roll calls, two-way guardian exeat "
            "consent, QR gate control, visitor logs and 17 operational "
            "reports for Ghanaian senior high schools."
        ),
    },
    "features": {
        "title": "Features",
        "description": (
            "Student records and bunk charts, offline roll calls and muster "
            "sheets, exeat approvals with SMS/phone guardian consent, QR gate "
            "terminal, visitor register, ID cards, conduct and 17 reports."
        ),
    },
    "services": {
        "title": "Services",
        "description": (
            "Demonstration and consultation, school configuration, CSSPS and "
            "roster data preparation, staff orientation, subscription support, "
            "technical assistance and SMS guidance."
        ),
    },
    "how_it_works": {
        "title": "How it works",
        "description": (
            "Four steps from an initial discussion to running boarding "
            "workflows: requirements, configuration, student records and "
            "bunk placement, and staged go-live."
        ),
    },
    "pricing": {
        "title": "Pricing",
        "description": (
            "Subscription and per-student pricing for the SHS Boarding & Dorm "
            "Management System, with SMS charged separately per message sent."
        ),
    },
    "faq": {
        "title": "Frequently asked questions",
        "description": (
            "Answers on student records, CSSPS imports, double-decker bunks, "
            "dumsor roll calls, guardian SMS consent, QR gate control, "
            "visitor logs, pricing, onboarding and student-data privacy."
        ),
    },
    "contact": {
        "title": "Contact",
        "description": (
            "Contact Eden Creative Systems about the SHS Boarding & Dorm "
            "Management System by phone, WhatsApp or email, or request a "
            "demonstration."
        ),
    },
    "demo_request": {
        "title": "Request a Demo",
        "description": (
            "Request a demonstration of the SHS Boarding & Dorm Management "
            "System for your senior high school."
        ),
    },
    "privacy": {
        "title": "Privacy Policy",
        "description": (
            "How Eden Creative Systems handles information submitted through "
            "this website and information held in school environments."
        ),
    },
    "terms": {
        "title": "Terms of Service",
        "description": (
            "The terms that apply to use of this website and to evaluation of "
            "the SHS Boarding & Dorm Management System."
        ),
    },
}
