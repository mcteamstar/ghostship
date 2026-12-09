## 1. Resolve and use the loopback session

- [x] 1.1 Add bounded IPv4/IPv6 probing, literal-address minting, and a read-only check that verifies the new cookie on the same address.
- [x] 1.2 Publish an atomic versioned address/cookie record with mode 0600 and update the spawn helper to validate the literal, format the URL, and preserve its request restrictions.

## 2. Integrate with crew lifecycle

- [x] 2.1 Use one serialized provisioning path for launch, wake, refresh and Captain preflight. Validate, publish, then record the pair. Hold dispatch on failure and reconcile on retry. Remove independent cached-cookie republishing.
- [x] 2.2 Upgrade retained crew helpers and cookie-only records before Captain first dispatch or continuation, including on the healthy running fast path. Preserve the workspace.

## 3. Verify and document

- [x] 3.1 Cover IPv4-only, IPv6-only, invalid addresses, failed mint and publish, concurrent refresh, and retained helper upgrades. Reproduce the Carrier IPv6-cookie/IPv4-request 403, then verify task listing and reviewer dispatch succeed with one literal address.
- [x] 3.2 Document loopback selection and diagnostics.
- [x] 3.3 With deployment approval, verify the in-crew task list and an Indy reviewer dispatch on Carrier and Corsair.

Corsair validation: 2,241 unit tests passed with four skips. A fresh Kiro
crew used version 1 session state on `127.0.0.1` with file mode `0600`.
The in-crew spawn list succeeded and Indy dispatched Wraith and confirmed
the task in the list.

Carrier validation: deployed Ghostship `e4e3dd4a` through Adjutant.
The retained Kiro Indy crew received versioned session state and its
previously failing spawn list succeeded. Captain continued its existing
check-in and dispatched Wraith (`a7c6a0a26de51846`).
