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
        DROP TABLE IF EXISTS `child_caregiver`;
        DROP TABLE IF EXISTS `child_invite`;"""


MODELS_STATE = (
    "eJztXetz2ki2/1e6+DJ2XcJIQgJB1XzAQBI22PhisjvZ0ZS21WqwKiAxeiRx7c3+7be6W2"
    "o9wQjzsldfDEh9ZOl0q8/jdx7/rq0cEy+9Rg+7FnqsdcG/azZc4VoXZM7UQQ2u1/FxcsCH"
    "xpIOhfEYw/NdiPxaF8zh0sN1UDOxh1xr7VuOXesCO1guyUEHeb5r2Yv4UGBbfwVY950F9h"
    "+xW+uCP/6sg5plm/gH9qKf66/63MJLM3Wrlkn+Nz2u+09remxk++/pQPLfDB05y2Blx4PX"
    "T/6jY/PRlu2TowtsYxf6mFzedwNy++TuwueMnojdaTyE3WKCxsRzGCz9xOPuyAPk2IR/lu"
    "179AEX5L+8k0S5LavNlqzWQY3eCT/S/skeL352Rkg5cDer/aTnoQ/ZCMrGmG/fsOuRW8ox"
    "r/8I3WLuJUgyLPR8N8vCiGHbeBgdiJkYL5wDcXEFf+hLbC98ssAlRdnCs7/3pv2PvemVpC"
    "jX5GkcFyK2xu/CUxI7RxgbM5K8GiWYGA5/nQwUBWEHBoqCsJGB9FyagcixfczewTQT//Yw"
    "uStmYoIkw8jPtuXYf5gW8utgaXn+n5fJ1i1cJE9NbnrleX8tk8y7uu39nuVrfzy5oVxwPH"
    "/h0qvQC9zUfv4kW+b8a+LlJwcMiL5+h66p5844krNpbP7USlplj0AbLiivyBOT5wuFyIcA"
    "uqYF7SIBw89tFTGL5KjnhExNCww0l7XAbDVVLUDtjlDLTEnBEHA1nA7AN7EhAKkhgg+fe9"
    "PBqHd33dBszdYCNFdkLTBkE2kBUkxBC5AoIi0wpI4M/hXdX8My/6UFhqogoAVIngtaABEW"
    "6mBwQw5gTCjac3q23SYX7Kgy+S4LYDgdaIHRFITwAvyiOruohOVG7fCS8sZabBSWiTt4bV"
    "KzI0nNZlsSmi1VkdttRRW4+Myf2iZHb0YfiChNvXTPy1a8gtayjFDgBIcRC3tyuUaWtUoW"
    "qcHfCy1AqqhoATTJ2jdbikwPkXWK2lDJvlpnk8Jr6HnfHdfUH6H3WIb1OcIzS+aagdyntQ"
    "+0wFTIHoEkE10Ml+lnCeZG41+ntqPsouwom3UdJafqGJbrP+om9Au4OIA+LuZimirDS3LY"
    "t1a4EZ0/3Uol4o1tBKoC2EoFRKghBMQO2UuaKhd1SEAi4GITqWQbgUgl1J2OudsC3zIbg9"
    "5smOH1Atsmdsus1phir/UabrIHYOxtbzwE/wfeD+mXK85DVWBsi5jO9uhQDbn7PB5f77NT"
    "iLvp9FtU+txm/OjYWLeDlVFuArJ0Z54GsqQlgzOZrOuk7KMT0xLULhBEQZSastJqq3vNgL"
    "TLDEibZ0DK21QuJhzSYYFZNQh3jA2mVYpy22ZDvlzoNu5iaE7s5VO4HLZwdza6HT7Merf3"
    "KZOLbCfkjESPPmWOXrUyM8EvAv4xmn0E5Cf45+RumLXM+LjZP2vknmDgO7rtfNehmdDSoq"
    "MRY1ITG6zNPSc2TVlN7Fknlt58CQM98WY/WkvTxQWOu5uQ8v2nKV5Cv9hTFxrefXKVy5zj"
    "n9HCjY7Gc52QMIH3qPvOV2x7L2PEfeA9zsh1XjEzvEfoYlM/4MroQxcvrG/4QtX0nbgCEc"
    "JrsuFZ9jfLxy9cJ5QtI3qlU+ogB14o2PbPwY5LWiLHdHWyXbXAz8m3281OTsSH7ODhDDVS"
    "US7ybcYnuVdTBFJDAv2Po/GAuTQHN6D/cdj/1AXo8SvbOfTv2Fo8+vrXBbgSGgr4DxAVoS"
    "FcAy2QBFFmlp0a2SLQnKvEVSnwI0hU1KR3lOjKZkdm9sqpfZfsiSrHZUnHZeXfqfw7KSSF"
    "+nJU7ssxDPrWdxDi9rCp0E2hBTvUHi727+xoFf8XO3hESdACUzDNOmdzfCzEiC7Iw8NlRc"
    "E6x8hawWXxDKTosiudETbCC5x0QhIC7+VLddgf3fbGV0pdohz1/loSNSnBajnHT7hcYndh"
    "FallM/xjg5BLEZ13RR8C+J4Nf59tB765wT6e3H2IhmfR8Axi4RTqupuZygkqhhYy1IRPCL"
    "pYR0voFTB28+abIzy/d1cxKAhvCFyH7ZiiFgiC0SZHyPaLMNVqWyaBQg0kqinwPr91m5JE"
    "YwTadNNWqI5s8HgBoh2z2ACZYfp7beeH11vIvyO2IVy4eD+vcdEFLsrHWBT0QSIuzA6bKN"
    "AkukzL1AIDwg6ZpJZMJkllXn+JwN8QCeKLxcMlOSYj3m11OVdYwptwOVdYwhud2JybLxO4"
    "dcSIrwuZyZP5TnKITZ7peY6/d1xsLexP+IlyfWR7PrRRka1fEBV5edze5Fmtg5oLv3PfXX"
    "YxObZu4iVmhlC/99DvDYa1n7sgXms3vtGXoj2JS70u7qYlcgTPHMKL/xawngrTOBqmkXpl"
    "CqCN7Cu1GeFYZ0fuAnSgDjGhkNRh4U9FcEdmSAr0aIL76fChPx3dz0YTHs5dHsjoIJFGwo"
    "opVINYDNTEI/FX1N/ZBFczx/Udy8NsCDEJZYWGzgpyNB51EDU+oGFQo0O97mr2O4bIUEAm"
    "ySrdcwIXYbpa6wVnfegHXsEJ04IL2/Esj1x6dDcY/g4s80d6DINJQjUdXEWoSR3EmjsYDB"
    "/614Rvk/4UMFM4ihBmhnLITQmS5xOMTmYQdV0m46YyXECKDBkLmUkMrkTxV4niTZAMM0XI"
    "oq9EwGLg1OsGD0s2OpD4m2WRuaIj8y2O1mq3ZT4FqCULYIVNC9GdgJvjhgDV5B2cGqxKTU"
    "mFWZXErBKvR7E7amgHq5zmlZqAzCXOHQGe3LK6qQ1Ms+9H47F+0/vQBdG3fTxIhw84ZNvQ"
    "3hPAqc/N+8/340lvMBx0QfSNbnz6YHI37ILom2b3J3fvR9NbMpB/1ewPn0eDYTg2/q7Z73"
    "ujMRnKPi9jxtLCoiRkWUj8QuTyoK7drFJABL1C5IipMm8vokKE+mkNU+hEnttQlDNRQoPW"
    "Cep2DPjy0fHWlg+XelnQPUf4SpCKE6SScp1Hxz+obokLRPEWiKKY/MxARah3US3LQASgME"
    "yVAhBEPYK4KTCnNnVTtxHTdujiZhmIhkBhCkSUMZKPyND668Ov/2OjFPH0BB52dcteBwWe"
    "y12mN01/diCqAJhg6R2GKimAzzpUlUYsbX6NBUycfGMqMs0ZE2PtHMvUWpmTy6HmjvhFVv"
    "jsJn22iZ+8xvC0WvvOSi+N0OYIX8n+d2qk1lrBBdY933HJ51f8VOZdKSQ+84vy0CQrXIBy"
    "I5EF1Q4Ts8k7wEJlxCax0s0Wkvffu0Rpl81LlDbvXuRclZPzBuGWCkd7oxObd7MngoiPFX"
    "p8IXN4CQgaj4B/IXz2CnObsthZcg3tD5zFrs4XIiO3/EKvi63lgJEklmuZBSZ5xLKJjWfO"
    "xMbPM+5DdKFLVUaLWVYCHkosjQJwKL1wNkNDq/S4UsAQN2NNWVW34kOpkSmYSAa3w8Go3z"
    "s6SJRIuomfWQ9sy69nD7pO4OO6ZmcOm45HNPK5465yJNDTbYxNbObOIMeeWya2EW5oNr0y"
    "sw8TV2MHiBpsQmv5pCMnsP0rblK2OjK3MgkXr8OwOa1Gy8IoDJEptERrsVshHti7H2X4F6"
    "cLUJahCA4i88SRnxNDMwkWVsBMlUx0an+mZXuBS7QdHTlFEmmL/Z6jPLuXK+eT78SlNeAR"
    "3PHHBlAsH690D/9ValoSNGefkKzbMYxYeHhHIhUyWzOm09RWGfKOmAyNRED4gyHvzCGNOt"
    "Q9w+vmgSvTDRb6Grsry28g7xsYzYa3+sPwf0NHtKwm/w+hgu39HThHmG174WLTKixUue01"
    "TFKdfcafm0ekzhHzoDGQgQAHrCghNAU5hhmS5RBbLLyjI4p0RdGiRDIN31BYfAfPlqiDqG"
    "AOnXA5WjEsuB5JOM7GoA5sUm2ORpGgPavqHMFrbToeJqtYjxwyJZLfcrSXkwB3CCd2lPem"
    "1uWd896I5rtv0EBEe+5cznEXrMaafd/rfxrOyNo2mxhp9qx3M2a/aaiS3e/dP3weD+kBDI"
    "mlIHUEzf4w7d12wUKzB9PJfRdwAdkyVBLtMexTCojEvaoAHj7zM2EcFIA2lv20UZfOUO7l"
    "GzvctHFb6TeR71ElJQ7TskWJa9WitE2Lno3uvkRac8xP3yFQvgmfCnw0Dyu4XG7kZ5ryvO"
    "wsa5o0pXaLs4382Ma4h9veeJznHJ/BApPOcZYY2hvSZpN0GbYZjrPLvruXtVHsyzjEznsz"
    "mYxTLvWbURYf/Hx7M5xeiZmNOc/UjP1f8hUvoD7za77RfwGec1vQoAmlLe5TyOAwW0NAfD"
    "NltE1O8EoQ8RNY0NTXta+GwYnPHQE07Y27gPzV7OHvs+H0jvyOvl2IXhB7Evdld+YS5442"
    "+DL9fN8F9INoZ1/08Aj/qtn3k38MhtMuYJ+xzsc+Ezpf+EWzJ6O72e3wbtYF0TfN7k+HRA"
    "ekH5o9/DLUmS4YfdPsh8/395OH0Wwy/dIFiR+aPZz1u2A461+GkRy7mUuaRmnCy7GLakJD"
    "EEhlkIZwuMIgzRKFQRzk6t/gMsC6Z8O19+iU6pNRTH2AlhkH9QuaNDnDFFTAQh0Nk3qTEH"
    "Mf0LwSQ0BEVAvzNrhyA1t3kJtGc8jtv7zK0MF6b6Q8R2G8ITatwnjUrcpqnrjSWKuwqjcY"
    "fVOFVb3Ric3X7s2nux05V+5CZvQSgqyySbgvjLV6vQn12ZCrgoW1f+QVXEJ3dbCgqx652u"
    "vibh4zWTqLgzFk4Hh47CxeGUuO22SNBJoVdlgLI9C2tVeLhuzSW61jYqKs02TvlsiyUyjo"
    "x3xq2bD8rEq+xyVSkVoKy6tkoHEmoICmuSAgdoVGQzx9tzTLxFWQUJE42hYkxNi2RwvIHO"
    "FFNYKsecFqBd2neqLegFcH36FrW/ZC96wF+UnrIfrW2qsD0/LQElor7AKFwX08HCJ0UJPE"
    "l8s0cCsL7E0o6nkL7DI19bezMb6oQ+uuOn0UrX4ijf7Ys3Ncff5lpZJ4L5miOknJRjNbii"
    "Txxja7amSoNe/QELy2ylFMaLZI8GQT5Rp0PkuQ0rZa4P7zw0d9Nvk0vKuDv/fuR4M4QkUy"
    "TR4rjwXa27ZNA8JoBJcqCIA880Ng8BtmgSwSjxDL1AQKI74bgD4/+A1g21w7lu0nItNU1N"
    "Bsdj7ZUpeXGSoZtd+fjMe92RAE/lxdGbJuWDYPeSvohRqyyVRlGv7eRLzdr4FE8h/nBjpT"
    "DSG+biodtKwOyl+3XXF2TnDWdr17wuxHyW1eS0rLLNd3l1O8znj/o/TXhYFfionR+IqFSb"
    "QNIt/6VpS/9wzQFtOdEGPj73oFsVUGXgWxVRNbVQC/ZD2yqgB+sgrgx8RLsuDa1tx1jr/t"
    "ksCuQz56FzglCXwgRaZ91QzE457QXGDJdEWVj3cnThn17USyu94b96a3dXAv/ue+BVgUFs"
    "vG25hq/UcmW992fGv+xHOaPB+6PisJ+eexjF3K4srOLWvnZmYqG9e/SdRnyDbJ+suV88/I"
    "9ZTwLhTcscGhXhcJayKns9Vwo5egRFHVNNXF9IE8SG5gvv4pts3SHErSXAx/EvMG/gfEWV"
    "ngHRBpEonKSjkixArPRhmCrPL7iyG9AtaSAqY2ec49ok0ThJUVnOLqEnq+TrucFcEsmxdt"
    "lu6CyiSH3vIOYhX2Ozmn9iYFIwYPaDp5OJgGahsqK6kvgKtPD7OjrO/KH/EmzNa8PyJXbu"
    "eolXouZDovwXZNq/QvtF5fa7m4rP2aW1KXacFG0ZBbbdhEyOROVmwUs7mfIYsM2gumRaFl"
    "Wg/GUBXzWRO2mAxogSSIrIQ/BXSJbGE/aJOYZofXCTKojIq6rIZNWFkxEjoMtYhFzDq90P"
    "YztNdMK1WvrQ6IrcyavVIKMSxbwiKxIsjbVNQO7y+DFNTispNUEfgl8wDRABn9UgeWp/vw"
    "K7Z/o9yMKcIiOOGttlX5indcZ2wiZdt/qdO1GlPFw39paLa3dHwOhocFVCCFvlmFlxy7rq"
    "JaLAi3eNFwpIq0CgvRUqMjlHOinOiPSysG4WbY3YdB4hR3R1ioJyaAlQhiRfBUTH+0OvN0"
    "mXLybOQ5O0pGB2F9fkyFtedF8SxHHX6KYwh2dF7QZR4pXoR3x3NaRG9U5bco67dITdKuWn"
    "eK6HJsxfh9bR9fT6YLugScHI0/dxOegm0qrhn14n1qN04fO18+EgLlLXROdkL7vHieyG6T"
    "EljgV0YLCoTZixf4IQHtR4y+7mdApigvyoB83p6PFaxIHkPUJkOFDi3rZmI1CnsjonSPvu"
    "dvxjbNQaqVaVqZppVpupNpmmkrXGCX5hsPbzZKwx6lqcG7GKS00Vuus9JV1AsJtSV6XjTi"
    "2OHM4E06WaFdwbsX8DCAo1kSnBeVKVHWlHiTnuNastcb74b7Xyu6827lqpHLMd6yKtysap"
    "dzGdrQ8+1yilbrAXhXxemdQpUc2d+YJV+sR4and1AirXjk/hpkFCRHksRYwpnIbOrdtcVj"
    "KYbs+SqtsKxWyPLmHqFXKvkmTXXWVLBaZlGaIiR9h4S2EOIvDx977ySlRcORWiT7MUprlI"
    "U8hhK6kJgTDzLYaq8K/C15B69pS97oNSWnMkFjP9aWi7099Pc05aXp7wTMYjFie2jur0RT"
    "j7ixVVWHCOH1fhZahvQAU3zQKpcU7DTaDOnmMwyuiPRoqYhBoBTm4COpLaeGUC8DNnnGtg"
    "ENg76hwkY/xRteJi7+5uznwE9TXtoioVnuG/ryHMRB/5YWwZt05lRhgImd3Hgq7VLgtIfw"
    "LZytP8aJHTiVg+y4/GWGmVuawxFd5Ser/GQn95OFi69yk4XcS7/Ez/MvIcVOy8PL6SadZW"
    "FesKfY+DCcsf5bJ/U2/vx/hNBkMw=="
)
