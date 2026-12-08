from tortoise import BaseDBAsyncClient

RUN_IN_TRANSACTION = True


# 초대 하나에 아이 여러 명 + 1회용 PIN (12/8: 초대는 보호자 단위, 볼 아이는 주보호자가 고름, 수락할 때 PIN 확인).
# - 기존 초대의 아이는 child_invite_child로 옮긴다.
# - 기존 초대에는 PIN이 없어 수락할 수 없으므로, 아직 안 쓴 초대는 취소 처리한다 (주보호자가 새 링크를 만들면 된다).
# - downgrade는 초대마다 첫 아이만 남긴다.
async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `child_invite` DROP FOREIGN KEY `fk_child_in_child_3e46f5d2`;
        CREATE TABLE IF NOT EXISTS `child_invite_child` (
    `invite_child_id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `child_id` BIGINT NOT NULL,
    `invite_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_child_invit_invite__09f2ef` (`invite_id`, `child_id`),
    CONSTRAINT `fk_child_in_child_1b065a67` FOREIGN KEY (`child_id`) REFERENCES `child` (`child_id`) ON DELETE CASCADE,
    CONSTRAINT `fk_child_in_child_in_df51d3cb` FOREIGN KEY (`invite_id`) REFERENCES `child_invite` (`invite_id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COMMENT='초대로 보여 줄 아이';
        INSERT INTO `child_invite_child` (`invite_id`, `child_id`) SELECT `invite_id`, `child_id` FROM `child_invite`;
        ALTER TABLE `child_invite` DROP COLUMN `child_id`;
        ALTER TABLE `child_invite` ADD `pin_hash` VARCHAR(64) NOT NULL DEFAULT '' COMMENT '1회용 PIN 6자리의 HMAC-SHA256 (원문은 저장하지 않음)';
        ALTER TABLE `child_invite` ALTER COLUMN `pin_hash` DROP DEFAULT;
        ALTER TABLE `child_invite` ADD `pin_failed_count` SMALLINT NOT NULL COMMENT 'PIN을 틀린 횟수 (5번이면 이 초대는 못 씀)' DEFAULT 0;
        UPDATE `child_invite` SET `revoked_at` = NOW(6) WHERE `accepted_at` IS NULL AND `revoked_at` IS NULL;"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `child_invite` DROP COLUMN `pin_hash`;
        ALTER TABLE `child_invite` DROP COLUMN `pin_failed_count`;
        ALTER TABLE `child_invite` ADD `child_id` BIGINT NULL;
        UPDATE `child_invite` i JOIN (SELECT `invite_id`, MIN(`child_id`) AS `child_id` FROM `child_invite_child` GROUP BY `invite_id`) c ON c.`invite_id` = i.`invite_id` SET i.`child_id` = c.`child_id`;
        DELETE FROM `child_invite` WHERE `child_id` IS NULL;
        ALTER TABLE `child_invite` MODIFY `child_id` BIGINT NOT NULL;
        DROP TABLE IF EXISTS `child_invite_child`;
        ALTER TABLE `child_invite` ADD CONSTRAINT `fk_child_in_child_3e46f5d2` FOREIGN KEY (`child_id`) REFERENCES `child` (`child_id`) ON DELETE CASCADE;"""


MODELS_STATE = (
    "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"
    "P71aA84vf/B6IoPB0="
)
