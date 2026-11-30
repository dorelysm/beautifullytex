# Introduction {#sec:intro}

## Purpose

This Software Requirements Specification (SRS) defines what **ClinicBook** shall do. It is written for the clinic's management, the development team, the testers and the data protection officer. It follows the structure recommended by ISO/IEC/IEEE 29148 [@iso29148]. Requirements use the word *shall*; each one has a unique identifier such as @FR-001 that stays stable across revisions.

## Scope

ClinicBook is a web application with two user interfaces: a patient portal for booking, rescheduling and cancelling appointments, and a back-office for clinic staff to manage availability. It sends appointment reminders by SMS.

Out of scope for this release: payments, video consultations, electronic health records and integration with insurers.

## Definitions and abbreviations {#sec:definitions}

The terms below are used with the meaning given here.

```{=glossary}
```

## References

- ISO/IEC/IEEE 29148:2018, *Systems and software engineering: Life cycle processes: Requirements engineering* [@iso29148].
- W3C, *Web Content Accessibility Guidelines (WCAG) 2.2* [@wcag22].
- Regulation (EU) 2016/679, General Data Protection Regulation [@gdpr].

## Document overview

@sec:overall describes the product and its context. The requirements are in @sec:functional (functional), @sec:nonfunctional (quality attributes) and @sec:interfaces (interfaces, data and constraints). @sec:verification summarizes the requirements and shows how needs, requirements and tests trace to each other.

> [!NOTE]
> Click an identifier such as @NFR-001 anywhere in the document to jump to the requirement card.
