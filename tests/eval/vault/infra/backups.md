---
title: Backups with restic
tags: [backups, infra]
---
# Backups

Every night restic pushes an incremental snapshot to object storage, encrypted with a key
held outside the cluster. Retention is fourteen daily, eight weekly, twelve monthly.

A restore is rehearsed on the first Monday of the month, into a throwaway namespace.
