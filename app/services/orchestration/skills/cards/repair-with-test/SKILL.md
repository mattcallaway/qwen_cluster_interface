---
name: repair-with-test
description: Prepare a narrow repair after a defect has been localized.
---

Use the failing example to identify the invariant to restore. Limit the edit to its owning function and necessary callers. Leave unrelated behavior and tests intact. Include a boundary case that would fail under a hardcoded solution. Follow the existing patch response format exactly. Leave execution and acceptance to the controller.
