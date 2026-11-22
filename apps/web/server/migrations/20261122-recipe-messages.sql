CREATE TABLE IF NOT EXISTS recipe_messages (
 id TEXT PRIMARY KEY, kitchen TEXT NOT NULL, sender TEXT NOT NULL, recipient TEXT NOT NULL,
 revision INTEGER NOT NULL DEFAULT 1, revoked INTEGER NOT NULL DEFAULT 0, payload TEXT,
 FOREIGN KEY(kitchen,sender) REFERENCES kitchen_members(kitchen_id,user_id) ON DELETE CASCADE,
 FOREIGN KEY(kitchen,recipient) REFERENCES kitchen_members(kitchen_id,user_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS recipe_messages_inbox ON recipe_messages(recipient);
CREATE INDEX IF NOT EXISTS recipe_messages_outbox ON recipe_messages(sender);
CREATE TRIGGER IF NOT EXISTS revoke_recipe_messages AFTER DELETE ON kitchen_members BEGIN
 UPDATE recipe_messages SET revoked=1, revision=revision+1, payload=NULL
 WHERE kitchen=OLD.kitchen_id AND (sender=OLD.user_id OR recipient=OLD.user_id) AND revoked=0;
END;
