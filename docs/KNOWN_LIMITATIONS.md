# Known limitations

- OTP is not implemented. Google sign-in is optional and requires a configured OAuth client.
- Push notifications are not implemented. SMTP is used for employee welcome messages and
  birthday/work-anniversary reminders; workflow notifications remain in-app.
- Login rate limiting is in-memory and only reliable for a single application instance.
- The JWT is stored in localStorage, trading convenience for an XSS exposure risk.
- Browser APIs cannot reliably detect mocked or spoofed GPS. Automatic geofence attendance and
  periodic location samples are foreground-only; browser suspension, closed apps and denied
  permissions prevent reliable background sampling. Samples do not prove continuous presence.
- Automatic check-out requires two continuous minutes of valid outside GPS samples while the app is
  visible. Unavailable or imprecise samples reset the exit timer; missed checkouts still require
  regularisation.
- Leave cannot cross calendar years and does not include carry-forward or encashment.
- Leave and WFH approval is a single approver step.
- Files are stored in the database and are not suitable for large-object scale indefinitely.
- SMTP delivery depends on the configured provider and can be delayed or rejected.
- Free hosting can sleep or lose local state. Production should use managed PostgreSQL and an
  always-on application instance.
