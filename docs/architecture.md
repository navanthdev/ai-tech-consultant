# Architecture

```
frontend
  ├── KnowledgeChat  -> task1 /query
  ├── InboxReview    -> task2
  └── ScopeBuilder   -> task3

task2 inbox agent ---- knowledge client ----+
task3 scope workflow ---- knowledge client --+--> task1 knowledge brain
                                              |
                                         vector index + documents
```

Task 1 is the only service that crawls and embeds source material. Task 2 and task 3 are clients of its query API. Reviewers correct drafts in the frontend; those corrections go back through task 2 `feedback-service` and task 1 escalation records.
