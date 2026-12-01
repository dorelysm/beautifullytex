# A worked example

This chapter applies the advice of the earlier ones to a short memo.

## The draft

The first draft buries its main point in the third paragraph. The reader has to read everything to learn what is being asked.

## The revision

The revised memo opens with the request and gives the reasons afterwards:

- state the decision that is needed;
- give the deadline;
- list the options, with one line each.

```python
def memo(decision, deadline, options):
    """Return the memo text in the order the reader needs it."""
    lines = [f"Decision needed: {decision} (by {deadline})"]
    lines += [f"- {o}" for o in options]
    return "\n".join(lines)
```

The same structure works for reports, emails and chapters of a book.
