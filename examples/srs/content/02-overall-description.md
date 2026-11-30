# Overall description {#sec:overall}

## Product perspective

ClinicBook replaces the telephone and paper diary currently used by the clinic. It is a self-contained web application that talks to one external system, an SMS gateway (see @IR-001). It does not exchange data with other clinic systems in this release.

## Product functions

At the highest level the product shall:

- let patients register, sign in and manage their appointments (@FR-001, @FR-002, @FR-003);
- let clinic staff define when practitioners are available (@FR-005);
- remind patients of upcoming appointments (@FR-004);
- protect personal data and keep records for the required period (@NFR-003, @DR-001).

## User classes

| User class | Description | Technical skill |
|:-----------|:------------|:----------------|
| Patient | Adults booking for themselves or for a dependent | Low to medium |
| Clinic staff | Reception and administration | Medium |
| Practitioner | Doctors, nurses and therapists who see patients | Low |
| Administrator | Operates the system and its accounts | High |

Table: User classes of ClinicBook. {#tbl:users}

## Operating environment

The system runs as a containerized service in an EU data centre (@CR-001) and is used from current versions of the major desktop and mobile browsers. Clinic staff use a desktop browser.

## Design and implementation constraints

Hosting in the European Union (@CR-001) and the accessibility level in @NFR-004 apply to all design decisions. The team uses existing identity and notification libraries rather than building its own.

## Assumptions and dependencies

> [!WARNING]
> The SMS gateway contract is not signed yet. If its API changes, @IR-001 and @FR-004 must be revisited.

- Patients have a mobile phone number that can receive text messages.
- The clinic provides practitioner schedules in the first month after go-live.
- A 99.5 % monthly availability target (@NFR-002) is acceptable to the clinic.
