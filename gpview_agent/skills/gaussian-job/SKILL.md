---
name: gaussian-job
description: Write a Gaussian input in experiments/ and run it so the output is logs/<name>.log. Use when someone asks to create, save, or run a Gaussian job.
version: 1.0.0
metadata:
  hermes:
    tags: [gpview, structure, gaussian]
    related_skills: [display-structure]
---

# Run a Gaussian job

Load this skill when the person wants a Gaussian input created or a Gaussian job run.

## Steps

1. Call gaussian_job. It writes experiments/<name>.gjf with %chk=experiments/<name>.chk and FormCheck, and always writes logs/<name>.log.
2. Report the gjf, the log, the .chk path, and the .fchk path. The formatted checkpoint is experiments/<name>.fchk.
3. Report the dump command exactly: rwfdump experiments/<name>.chk logs/<name>_633.txt 633R. Also report the formchk command that writes the fchk.
4. If Gaussian is not installed, say so. The log already records that and the two commands. Do not tell the person to paste the input or run it themselves.
5. For an existing gjf, pass its path. Do not rewrite a file they already have. Keep whatever %chk line it already has.

## Pitfalls

- Water, ammonia, methane, formaldehyde, and benzene have built-in geometries. Any other molecule needs geometry lines.
- Restricted open shell, NAMD, and NA-ESMD are not part of this job.

## Verification

- experiments/<name>.gjf exists and logs/<name>.log is non-empty.
