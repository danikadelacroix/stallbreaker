# 156 The customer's own page

**Status:** Built · **Owner:** Anushka · **Depends on:** 103, 125, 135, 145

## Why

Every plan that made a car late drafted a message for its customer, and then stopped: the service
manager copied it into a phone. The customer could not see where their car was, and could not
answer. A technician who found more work had no way to get the customer's yes. The customer is the
person every promise is made to, so they get a page of their own.

## Rules

1. The service manager can give a customer a private link for one repair order. It is made the
   first time it is asked for and stays the same after. Only the service manager gives it out.
   The link carries a random token and nothing else: the server keeps which day and shop it
   belongs to, so the link cannot be used to reach anything but that car.
2. Whoever holds the link sees that car only, with no sign-in: the shop, their first name, the
   vehicle, the job, where the car is (checked in, waiting for a part, being worked on, ready), when
   it was promised, and when it will honestly be ready (as the Customers page says, spec 135). A
   link that opens no car says so and shows nothing else.
3. A message the service manager sends ("Send" on "Tell the customer") appears on the page, with
   when it was sent. Messages are never sent anywhere else: no text, no email.
4. After a message about a later time, the customer can answer once: the new time is fine, they
   will collect the car tomorrow, or they would like a call. The service manager sees the answer on
   their list and in the bell. "Tomorrow" means the car is no longer promised today: its promise
   moves to tomorrow and the day's plans no longer count it as late.
5. The service manager can pass a technician's "Found more work" or "Need the customer's OK"
   (spec 145) on to the customer's page, with what the technician wrote. The customer says yes or
   no, once. The job's technician and the service manager are told the answer.
6. Nothing on the page can change anything but the answers in rules 4 and 5, and only for its own
   car.

## Not in this spec

Reading a customer's free-text reply, payment, and booking are not here.

## Acceptance checks

`tests/test_customer_page.py`.

## Where it stands

Built.
