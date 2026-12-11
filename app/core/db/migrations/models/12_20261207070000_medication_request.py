from tortoise import BaseDBAsyncClient

RUN_IN_TRANSACTION = True


async def upgrade(db: BaseDBAsyncClient) -> str:
    return """
        CREATE TABLE IF NOT EXISTS `medication_request` (
    `request_id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `request_date` DATE NOT NULL COMMENT '어린이집에서 먹일 날 (KST)',
    `daycare_name` VARCHAR(100),
    `class_name` VARCHAR(50),
    `symptom` VARCHAR(500) NOT NULL COMMENT '보호자가 적은 지금 증상 (병명 아님)',
    `allergy` VARCHAR(200),
    `note` VARCHAR(1000) COMMENT '보호자 추가 전달사항',
    `guardian_name` VARCHAR(50) NOT NULL,
    `guardian_phone` VARCHAR(20) NOT NULL COMMENT '숫자만 (01012345678)',
    `guardian_signature` LONGTEXT NOT NULL COMMENT '보호자 서명 PNG data URL',
    `status` VARCHAR(20) NOT NULL COMMENT 'REQUESTED: REQUESTED\nCONFIRMED: CONFIRMED' DEFAULT 'REQUESTED',
    `share_token_hash` VARCHAR(64) UNIQUE COMMENT '공유 링크 토큰의 SHA-256',
    `share_expires_at` DATETIME(6) COMMENT '공유 링크 만료 시각',
    `teacher_name` VARCHAR(50),
    `teacher_signature` LONGTEXT COMMENT '교사 서명 PNG data URL',
    `teacher_note` VARCHAR(1000),
    `confirmed_at` DATETIME(6) COMMENT '교사가 투약확인서를 보낸 시각',
    `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    `child_id` BIGINT NOT NULL,
    CONSTRAINT `fk_medicati_child_5c6280a1` FOREIGN KEY (`child_id`) REFERENCES `child` (`child_id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COMMENT='투약의뢰서·투약확인서';
        CREATE TABLE IF NOT EXISTS `medication_request_item` (
    `item_id` BIGINT NOT NULL PRIMARY KEY AUTO_INCREMENT,
    `prescription_id` BIGINT NOT NULL COMMENT '보낸 날의 처방 번호 (묶어 보이기용, FK 아님)',
    `hospital_name` VARCHAR(100),
    `prescription_date` DATE,
    `source_type` VARCHAR(20) COMMENT 'PRESCRIPTION | PILL_BAG',
    `slot` VARCHAR(10) NOT NULL COMMENT '먹는 때: 아침·점심·저녁·자기 전',
    `request_time` TIME(6) NOT NULL COMMENT '보호자가 요청한 투약 시각',
    `medication_name` VARCHAR(100) NOT NULL,
    `dosage_kind` VARCHAR(30) COMMENT '약 종류 (제형). NULL이면 확인 필요',
    `dose_text` VARCHAR(50) COMMENT '1회 용량. NULL이면 확인 필요',
    `method_text` VARCHAR(200) COMMENT '투약 방법 (먹는 약·바르는 약 + 용법)',
    `storage_text` VARCHAR(300) COMMENT '보관 방법 (가이드). NULL이면 확인 필요',
    `result` VARCHAR(20) COMMENT 'GIVEN: GIVEN\nPARTIAL: PARTIAL\nNOT_GIVEN: NOT_GIVEN',
    `given_time` TIME(6),
    `given_amount` VARCHAR(50),
    `result_reason` VARCHAR(300) COMMENT '미투약·일부 투약 사유',
    `medication_id` BIGINT,
    `request_id` BIGINT NOT NULL,
    CONSTRAINT `fk_medicati_medicati_a7507e99` FOREIGN KEY (`medication_id`) REFERENCES `medication` (`medication_id`) ON DELETE SET NULL,
    CONSTRAINT `fk_medicati_medicati_61bce8ed` FOREIGN KEY (`request_id`) REFERENCES `medication_request` (`request_id`) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COMMENT='투약의뢰서 약 항목';"""


async def downgrade(db: BaseDBAsyncClient) -> str:
    return """
        DROP TABLE IF EXISTS `medication_request_item`;
        DROP TABLE IF EXISTS `medication_request`;"""


MODELS_STATE = (
    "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"
    "Pq8IQFw8tRb92MBZ1T1A8nYcH1/wdya4YU"
)
