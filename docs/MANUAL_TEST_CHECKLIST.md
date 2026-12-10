# Manual test checklist

Test with real demo accounts first, then with approved Venxr staging accounts.

- Login as SUPER_ADMIN, HR_ADMIN, MANAGER and EMPLOYEE.
- Forced password change and logout invalidate the old session.
- Create and edit an employee; reset a password; import a CSV.
- Create a department and assign reporting lines.
- Configure an office from a real HTTPS browser location.
- GPS: inside geofence succeeds; outside geofence is denied.
- GPS: boundary behavior, accuracy rejection and no-office rejection.
- GPS: permission denied, location unavailable, GPS off and timeout.
- Switch airplanes/offline during a check-in attempt and verify the offline warning.
- Refresh the page with an active attendance session; live counter continues.
- Check out away from the office.
- Request WFH; manager approves; verify server unlocks check-in for that date.
- Submit leave; verify pending, overlap and balance behavior; approve/reject/cancel.
- Verify manager sees direct and indirect reports.
- Employee cannot use admin routes or approve their own request.
- Open a policy, download it and acknowledge it.
- Upload/view an expense receipt and test approval/payment.
- Create and complete appraisals and goals.
- Test Android Chrome installation and iOS Safari installation over HTTPS.
