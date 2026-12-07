---
title: ADR 001 - Postgres over DynamoDB
tags: [adr, database]
---
# ADR 001 - Postgres over DynamoDB

We chose Postgres because the queries are relational, the team already operates it and the
volume fits in one primary with a read replica for two years.

DynamoDB was rejected for the operational cost of modelling every access pattern up front.
