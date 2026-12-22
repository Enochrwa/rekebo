# Lost authenticator (staff)

1. **Has recovery codes?** They sign in with the phone code, open the verification screen, choose "Use a recovery code". One code works once. After getting in, they replace the codes and re-enrol on the new phone (Account → Second step sign-in).
2. **No recovery codes**: another admin (who has passed their own second factor) opens Admin → Roles → the person's row → *Reset second step*, giving a reason. The person loses every verified device immediately and sets up the new authenticator at next sign-in. The reset is in the audit log (`mfa.admin_reset`).
3. **The only admin lost their device**: use the break-glass path on the app host:
   ```
   cd /opt/rekebo/backend && uv run python scripts/grant_platform_role.py +250788123456 admin   # a second admin, by phone
   ```
   then reset as in step 2. Two people witness and log it.
4. If the phone was stolen: also revoke the person's sessions (`revoke_all_sessions.py --staff-only`) and change the role if there is any doubt.
