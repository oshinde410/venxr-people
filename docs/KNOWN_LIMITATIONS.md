# Known limitations

- OTP and Google sign-in are not implemented; email/password is used.
- Notifications are in-app only. Email and push delivery are not implemented.
- Login rate limiting is in-memory and only reliable for a single application instance.
- The JWT is stored in localStorage, trading convenience for an XSS exposure risk.
- Browser APIs cannot reliably detect mocked or spoofed GPS.
- Active sessions are not automatically closed; missed checkouts require regularisation.
- Leave cannot cross calendar years and does not include carry-forward or encashment.
- Leave and WFH approval is a single approver step.
- Files are stored in the database and are not suitable for large-object scale indefinitely.
- The placeholder logo and icons must be replaced with official Venxr assets.
- Free hosting can sleep or lose local state. Production should use managed PostgreSQL and an
  always-on application instance.
