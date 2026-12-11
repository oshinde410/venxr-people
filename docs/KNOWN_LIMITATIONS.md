# Known limitations

- OTP is not implemented. Google sign-in is optional and requires a configured OAuth client.
- Push notifications are not implemented. SMTP is used for employee welcome messages and
  birthday/work-anniversary reminders; workflow notifications remain in-app.
- Login rate limiting is in-memory and only reliable for a single application instance.
- The JWT is stored in localStorage, trading convenience for an XSS exposure risk.
- Browser APIs cannot reliably detect mocked or spoofed GPS. The PWA samples only while visible.
  The Android foreground service can check Wi-Fi while closed with consent and an ongoing
  notification, but Android may stop it after force-stop, a user stop action, or system termination.
  Wi-Fi observations are client-provided and can be spoofed on modified devices; neither method
  proves continuous physical presence.
- Active sessions are not automatically closed; missed checkouts require regularisation.
- Leave cannot cross calendar years and does not include carry-forward or encashment.
- Leave and WFH approval is a single approver step.
- Files are stored in the database and are not suitable for large-object scale indefinitely.
- SMTP delivery depends on the configured provider and can be delayed or rejected.
- Free hosting can sleep or lose local state. Production should use managed PostgreSQL and an
  always-on application instance.
