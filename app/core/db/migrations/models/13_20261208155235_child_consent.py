from tortoise import BaseDBAsyncClient

RUN_IN_TRANSACTION = True


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `child_consent` (
    `consent_id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `item` VARCHAR(20) NOT NULL COMMENT 'GUARDIAN | PERSONAL | HEALTH',
    `subject` VARCHAR(20) NOT NULL COMMENT 'GUARDIAN(보호자) | CHILD(아이 본인)',
    `version` VARCHAR(40) NOT NULL COMMENT '동의할 때 본 문구 버전',
    `agreed_at` DATETIME(6) NOT NULL COMMENT '동의 시각',
    `withdrawn_at` DATETIME(6) COMMENT '철회 시각',
    `child_id` BIGINT NOT NULL,
    `guardian_id` BIGINT COMMENT '동의한 보호자 (아이 본인 동의면 NULL)',
    CONSTRAINT `fk_child_co_child_5132df35` FOREIGN KEY (`child_id`) REFERENCES `child` (`child_id`) ON DELETE CASCADE,
    CONSTRAINT `fk_child_co_guardian_7bf9bc1b` FOREIGN KEY (`guardian_id`) REFERENCES `guardian` (`guardian_id`) ON DELETE SET NULL
) CHARACTER SET utf8mb4 COMMENT='자녀 동의 기록 (항목별)';
        CREATE TABLE IF NOT EXISTS `child_consent_link` (
    `link_id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `token_hash` VARCHAR(64) NOT NULL UNIQUE COMMENT '토큰의 SHA-256 (원문은 저장하지 않음)',
    `expires_at` DATETIME(6) NOT NULL COMMENT '만료 시각',
    `used_at` DATETIME(6) COMMENT '아이가 동의한 시각 (1회용)',
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `child_id` BIGINT NOT NULL,
    CONSTRAINT `fk_child_co_child_dba6f111` FOREIGN KEY (`child_id`) REFERENCES `child` (`child_id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COMMENT='만 14세 이상 아이 본인 동의 링크';
        -- 이미 등록된 아이: 등록 때 보호자가 3항목에 모두 동의했으므로(consent_agreed=true만 받음) 항목별 기록으로 옮긴다
        INSERT INTO `child_consent` (`item`, `subject`, `version`, `agreed_at`, `child_id`, `guardian_id`) SELECT 'GUARDIAN', 'GUARDIAN', 'draft-2026-11', `consent_agreed_at`, `child_id`, `guardian_id` FROM `child`;
        INSERT INTO `child_consent` (`item`, `subject`, `version`, `agreed_at`, `child_id`, `guardian_id`) SELECT 'PERSONAL', 'GUARDIAN', 'draft-2026-11', `consent_agreed_at`, `child_id`, `guardian_id` FROM `child`;
        INSERT INTO `child_consent` (`item`, `subject`, `version`, `agreed_at`, `child_id`, `guardian_id`) SELECT 'HEALTH', 'GUARDIAN', 'draft-2026-11', `consent_agreed_at`, `child_id`, `guardian_id` FROM `child`;
        ALTER TABLE `child` ADD `age14_notified_at` DATETIME(6) COMMENT '만 14세가 되어 본인 동의를 알린 시각';
        ALTER TABLE `child` DROP COLUMN `daycare_class`;
        ALTER TABLE `child` MODIFY COLUMN `birth_date` DATE NOT NULL COMMENT '만 19세 미만만 허용 (서버 검증)';
        ALTER TABLE `child` MODIFY COLUMN `consent_agreed_at` DATETIME(6) NOT NULL COMMENT '보호자 동의 3항목 완료 시각 (항목별 기록은 child_consent)';"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        ALTER TABLE `child` ADD `daycare_class` VARCHAR(50) COMMENT '어린이집·유치원 반 이름 (선택, 투약의뢰서에 쓴다)';
        ALTER TABLE `child` DROP COLUMN `age14_notified_at`;
        ALTER TABLE `child` MODIFY COLUMN `birth_date` DATE NOT NULL COMMENT '만 18세 미만만 허용 (서버 검증)';
        ALTER TABLE `child` MODIFY COLUMN `consent_agreed_at` DATETIME(6) NOT NULL COMMENT '보호자 동의 3항목 완료 시각';
        DROP TABLE IF EXISTS `child_consent`;
        DROP TABLE IF EXISTS `child_consent_link`;"""


MODELS_STATE = (
    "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"
    "Z2vwqUR/z+/5m7zIU="
)
