# TODO

- Add Directory sync, the Directory and later the Negotiator to bbmri. The same
  test data then feeds Directory sync and the Sample Locator, and the tests
  check both, e.g. the Directory's values through its GraphQL API.
- Add the ITCC project.
- Run each test only once what it needs is ready (the stack is up, its test
  data loaded), instead of retrying until a timeout. A test that fails for real
  then fails right away rather than after 10 minutes. `compose wait` alone
  doesn't do it: it can't tell a loader that hasn't started yet from one that
  never will.
