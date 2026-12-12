# transport/crew-api-auth Delta Spec (TRN-425)

## Changed Requirements

### Requirement: crew_id is validated on all internal crew routes

All `/internal/crews/{crew_id}/` handlers SHALL validate `crew_id` against
`CREW_ID_RE` before using it, returning 400 for invalid values.

#### Scenario: Invalid crew_id returns 400
- **GIVEN** an internal route request where `crew_id` contains `?`, `#`, or other
  characters not matching `CREW_ID_RE`
- **WHEN** the request is processed
- **THEN** the handler returns HTTP 400 without forwarding to the registry or upstream

### Requirement: Internal route 500 responses do not leak exception detail

When an internal crew route encounters an unexpected exception, the HTTP response
SHALL contain a generic error message, not `str(exc)`.

#### Scenario: Registry exception returns generic 500
- **GIVEN** an internal route where the registry raises an unexpected exception
- **WHEN** the exception is caught
- **THEN** the response body contains a generic error string
- **AND** the exception detail appears only in the server log
