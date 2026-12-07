from tortoise import BaseDBAsyncClient

RUN_IN_TRANSACTION = True


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `child_caregiver` (
    `caregiver_id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `created_at` DATETIME(6) NOT NULL COMMENT '연결된 시각' DEFAULT CURRENT_TIMESTAMP(6),
    `child_id` BIGINT NOT NULL,
    `guardian_id` BIGINT NOT NULL,
    UNIQUE KEY `uid_child_careg_child_i_6cac68` (`child_id`, `guardian_id`),
    CONSTRAINT `fk_child_ca_child_cf086af9` FOREIGN KEY (`child_id`) REFERENCES `child` (`child_id`) ON DELETE CASCADE,
    CONSTRAINT `fk_child_ca_guardian_4efb97ae` FOREIGN KEY (`guardian_id`) REFERENCES `guardian` (`guardian_id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COMMENT='부보호자 (공유받은 보호자)';
        CREATE TABLE IF NOT EXISTS `child_invite` (
    `invite_id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `token_hash` VARCHAR(64) NOT NULL UNIQUE COMMENT '초대 토큰의 SHA-256 (원문은 저장하지 않음)',
    `expires_at` DATETIME(6) NOT NULL COMMENT '만료 시각',
    `accepted_at` DATETIME(6) COMMENT '수락 시각 (1회용: 수락되면 다시 못 씀)',
    `revoked_at` DATETIME(6) COMMENT '주보호자가 취소한 시각',
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `accepted_guardian_id` BIGINT,
    `child_id` BIGINT NOT NULL,
    `inviter_guardian_id` BIGINT NOT NULL,
    CONSTRAINT `fk_child_in_guardian_e52dfa94` FOREIGN KEY (`accepted_guardian_id`) REFERENCES `guardian` (`guardian_id`) ON DELETE SET NULL,
    CONSTRAINT `fk_child_in_child_3e46f5d2` FOREIGN KEY (`child_id`) REFERENCES `child` (`child_id`) ON DELETE CASCADE,
    CONSTRAINT `fk_child_in_guardian_0b1d665c` FOREIGN KEY (`inviter_guardian_id`) REFERENCES `guardian` (`guardian_id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COMMENT='부보호자 초대 링크';"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `child_invite`;
        DROP TABLE IF EXISTS `child_caregiver`;"""


MODELS_STATE = (
    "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"
)
