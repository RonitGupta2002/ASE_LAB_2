Fix for TASK-ID: bench05_shared_errors:
- Changed `errors` from a class attribute to an instance attribute in `Pipeline` class to prevent shared state across instances.
- Verified that all tests pass after the change.