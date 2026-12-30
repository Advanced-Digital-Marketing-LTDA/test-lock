# The lock

- R-lock-1: A change that shows a banned behavior is reported under that behavior's number.
- R-lock-2: A new test that runs over generated inputs, asserts, and cites an approved rule is accepted.
- R-lock-3: Existing tests, saved failing cases, judge files and the lock can't be changed, by an edit or a command.
- R-lock-4: A push is refused unless the change is clean and the full test and mutation commands pass.
- R-lock-5: A report of passing tests is refused until the full test command has passed on the current code.
- R-lock-6: Only the user's own message can approve a change.
- R-lock-7: When the lock can't check, it refuses.
- R-lock-8: GitHub judges a pull request with the base branch's tests and commands, and refuses edits to the workflows that judge it.
