# 148 Parts counter first for technician shortages

1. A technician's missing-part report creates a task for the parts counter to check the local vendor. While that task is open, the report does not wait on the service manager or go into bulk Order Ahead.
2. The parts counter records whether the vendor can supply at the quoted price and lead time. The server checks the current spending limit and validates the resulting schedule before recording a confirmed order.
3. The parts counter can proceed only if no other assignment changes, no customer promise is newly missed or made worse, and the affected repair keeps its technician and bay. A job that has not started keeps its planned slot. A repair already under way may resume later within its promise.
4. A refusal, a manual request for guidance, unavailable vendor, excess spend, or a schedule exception sends the report to the manager with the reason. The manager uses the normal planning flow. An existing open plan cannot be replaced by this action.
5. The app records what the parts counter confirms. Supplier contact happens outside the app.
