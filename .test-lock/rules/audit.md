# The audit of existing tests

- R-audit-1: Every existing test is reported as bad, needing a citation, kept or clean, or the audit fails.
- R-audit-2: A test that fails on none of the breaks in the code it reaches is reported.
- R-audit-3: A bad test is reported with its file, name, rule, reason and fix.
- R-audit-4: The audit changes no file it judges.
- R-audit-5: A repository is not locked while a bad test is neither fixed nor kept by the owner.
- R-audit-6: Only the listed tests can change in a locked repository, and a rewrite catches every break the old test caught.
