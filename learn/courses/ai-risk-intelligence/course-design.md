# AI-Powered Risk Intelligence — design and release gates

## Positioning
Standalone, free, self-paced, reading-first Academy course. No prerequisite course. Use the book's published Chapter 7 (*From RAID Log to Risk Intelligence*, print pp. 103–131) as the conceptual foundation. This course extends it using original interactive exercises and a new fictional, industry-neutral case study, Project Cedar. Do not introduce real client data or identifiable real incidents.

## Learning outcomes and curriculum
Proposed duration: 3.5–4.5 hours, to validate after all lessons are authored.

| Section | Four lessons (proposed, except completed draft Module 1) | Practical outcome |
| --- | --- | --- |
| Getting Started | Welcome and outcomes; How this course works; Meet Project Cedar; Set up your workspace | Learner understands evidence, work products, and safe AI use |
| Module 1 — From RAID Administration to Risk Intelligence | Why RAID Logs Miss Risks; Write Evidence-Led RAID Entries; CRAFT Risk Discovery Lab; Build the Initial Risk Picture | Evidence-led RAID register, risk hypothesis, validation actions |
| Module 2 — Discover Connected Risks and Hidden Exposure | Cause-event-impact chains; Identify common concentration points; Dependency mapping lab; Identify hidden management-level risks | Connected risk map and bottleneck assessment |
| Module 3 — Challenge Assumptions and Prioritize Risks | Assumption challenger; Probability and impact; Velocity and recoverability; Risk prioritization lab | Prioritized exposures with evidence, rationale, and validation dates |
| Module 4 — Design Risk Responses and Escalation Triggers | Monitoring vs mitigation; Probability, impact, contingency; Define observable escalation triggers; Response-planning simulation | Owner-led response and trigger register |
| Module 5 — Build a Weekly Risk Intelligence Review | Snapshot comparison; Detect changes in exposure; Red-team the RAID log; Weekly review lab | Evidence-led weekly risk review, trend and decisions |
| Module 6 — Build Your RAID Intelligence Dashboard | Executive risk picture; Connected risks and assumptions; Decisions and actionable escalation; Cedar capstone | Complete Risk Intelligence Pack and dashboard |

Each module contains four lessons, resources, an assessment and completion tracking. Use fictional data and CRAFT (Context, Role, Ask, Format, Test). Every meaningful AI claim must be validated. No automated decisions, certification, payment system or prerequisite course.

## Prototype (review only)
Overview, four Getting Started pages, four Module 1 lessons, knowledge checks with feedback, an editable CRAFT builder, three CSV downloads, and a self-assessment. Prototype progress is stored under a dedicated browser key; existing Atlas keys and all shared production code are untouched. The prototype does not load the analytics controller, preventing test exercises from generating production events or changing analytics consent/cookies. Completion measures nine prototype activities only; it must not be confused with completing the full course.

Serve branch files using a local static server (e.g. `python3 -m http.server 8000` from repository root) and open `http://localhost:8000/learn/courses/ai-risk-intelligence/`. No publication or payment setup is intended for this review.

## Release gates (not part of prototype)
1. Review the content, case-study data, pedagogical pacing and existing Academy visual consistency.
2. Implement remaining modules using the approved structure; validate coherent Cedar snapshots, all exercises and downloads.
3. Add independent course registry metadata; preserve existing Atlas key names, progress and resume behavior. Update Academy, catalog, course navigation, My Learning and completion summary without exposing a false completion state.
4. Review analytics path allowlisting and course attribution. Keep consent behavior intact; never send learner text, responses or generated prompts to analytics. Test both courses with rejected/accepted/withdrawn consent; confirm event attribution and rapid navigation safety.
5. Test all lessons, progress, resume, resource downloads, keyboard navigation, and mobile/desktop layout; run original Planning & Estimation regression suite.
6. Update catalog to available only after full-course review and release approval. The existing planned entry remains unchanged until then.
