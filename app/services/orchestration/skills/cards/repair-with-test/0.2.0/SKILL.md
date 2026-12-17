---
name: repair-with-test
description: Prepare a narrow production-module repair after a defect has been localized.
---

Restore the broken invariant inside its owning function and required callers without hardcoding sample test inputs. Account for empty, zero, sign, and boundary edge cases directly in the production logic. Output code only in the exact required patch response format. Do not append test functions, assertions, or CLI runners into production modules. Leave unrelated behavior intact and leave verification to the controller.
