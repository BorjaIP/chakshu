---
title: Chunking strategies
tags: [rag, retrieval]
---
# Chunking strategies

Documents are split before embedding, and the split decides what can be retrieved later.
Fixed windows lose meaning at the boundary; contextual headers fix most of it because the
header travels with the chunk.

Overlap of ten to fifteen percent avoids cutting a sentence in half without doubling the
index. Chunk size follows the question: definitions want small chunks, procedures want large.
