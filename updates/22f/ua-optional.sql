-- Manual, global change. Back up the affected tables locally before running.
-- Removes all user-agent allowlists and blocks. Does not delete device pairings.
START TRANSACTION;
UPDATE users SET allowed_ua='[]'
 WHERE allowed_ua IS NOT NULL AND allowed_ua NOT IN ('','[]','{}');
SELECT ROW_COUNT() AS cleared_user_filters;
DELETE FROM blocked_user_agents;
SELECT ROW_COUNT() AS removed_blocks;
UPDATE echo_app_policy SET auto_lock=0, strict_ua=0 WHERE id=1;
COMMIT;
