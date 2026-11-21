---
name: rwf-extract
description: List records in a text Gaussian rwfdump. Use for rwf dump extraction of overlap, MO coefficients, or density matrices.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, wavefunction, rwf]
    related_skills: [fchk-wavefunction]
---

# Extract a Gaussian rwf dump

Load this skill for a Gaussian rwf dump, overlap matrix, or density matrix stored in dump text.

## Steps

1. Call rwf_scan. It reads text. A binary .rwf is rejected.
2. Report each record number and, when the dump prints it, the length.
3. Tell the user which records GPView's extractor knows: 514, 522, 524, 526, 528 through 538, 571, 633, and 635. Those hold overlap, eigenvalues, MO coefficients, densities, Fock matrices, CI densities, and CIS coefficients.
4. Do not parse a record body into a matrix unless a later tool is given that record's text. This skill stops at the record index.
5. Say the numbers still need the fchk basis map before they become bond orders or cubes.

## Pitfalls

- The dump token GPView searches for is the word length and the marker right):. A dump without record headers cannot be scanned.
- Do not upload the file anywhere. The old donate-a-log FTP path is not part of this agent.

## Verification

- Every reported record is an integer found on a line that contains the word record.
- format is text rwfdump.
