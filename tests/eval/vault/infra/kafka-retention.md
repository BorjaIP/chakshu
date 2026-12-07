---
title: Kafka retention and compaction
tags: [kafka, infra]
---
# Kafka retention and compaction

Topics keep seven days by default, sized by bytes not by time when the volume is spiky.
Compaction is enabled only for the topic that carries the latest state per key; a compacted
topic keeps the last value and drops the history.

Consumer offsets live in their own topic and are never compacted.
