---
title: Reranking with a cross encoder
tags: [rag, retrieval]
---
# Reranking

A first pass retrieves fifty candidates cheaply; a cross encoder reranks the top twenty and
the answer quality jumps. The reranker is slow, so it never sees the whole corpus.

Measured here: recall at five went from 0.72 to 0.91 after reranking, at the cost of 380 ms.
