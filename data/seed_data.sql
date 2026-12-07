BEGIN TRANSACTION;
CREATE TABLE lands (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            land_code TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            owner_id INTEGER NOT NULL,
            location TEXT NOT NULL,
            area REAL NOT NULL,
            price REAL NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            document_name TEXT,
            document_path TEXT,
            document_hash TEXT,
            document_cid TEXT,
            fraud_score REAL,
            fraud_status TEXT DEFAULT 'Pending',
            created_at TEXT NOT NULL,
            FOREIGN KEY(owner_id) REFERENCES users(id)
        );
INSERT INTO "lands" VALUES(1,'LAND-6E75D31B8D','durga nilayam',1,'maralubaghilu devanahalli, bangalore',20.0,1199990.0,13.25029,77.711969,NULL,NULL,NULL,NULL,0.658,'Review required','2026-12-02T10:01:50+00:00');
INSERT INTO "lands" VALUES(2,'LAND-E64CEE0A8D','Reddy''s house',2,'devanahalli',40.0,2499990.0,13.250279,77.712018,NULL,NULL,NULL,NULL,0.736,'Review required','2026-12-02T10:08:58+00:00');
CREATE TABLE transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tx_hash TEXT UNIQUE NOT NULL,
            land_id INTEGER NOT NULL,
            tx_type TEXT NOT NULL,
            from_owner TEXT,
            to_owner TEXT NOT NULL,
            payload_hash TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            block_hash TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(land_id) REFERENCES lands(id)
        );
INSERT INTO "transactions" VALUES(1,'0xf2f4a5ac44a24dd2cb2ce6d9f3870f3da329df6a761131776b6b3625ecdb1400',1,'LAND_REGISTRATION',NULL,'admin@landchain.local','8368148ebdb3ff6509b46f9d45455f741a95ca923ae31842f9b47b9b23fe55e4','GENESIS','39ae4ded59d1ccf3d5e46914b1b93f026d3e05843472476d278d9699d0468597','Confirmed (local demo ledger)','2026-12-02T10:01:50+00:00');
INSERT INTO "transactions" VALUES(2,'0x1a06102d22855fd38f88e3d3d9f9b0f89e4e2c223b6f6be5e794e82d356ca52c',2,'LAND_REGISTRATION',NULL,'vijaydurga507@gmail.com','4a469f380eeaacc87ad5eab2afb498f627ec33d493ddb08b76647bc75dedcf10','39ae4ded59d1ccf3d5e46914b1b93f026d3e05843472476d278d9699d0468597','a611e5ce1f035aad91a61a45479d0955f3ff2bec86b7d736f57d82cc35ea660b','Confirmed (local demo ledger)','2026-12-02T10:08:58+00:00');
INSERT INTO "transactions" VALUES(3,'0xa4377819d4fcd41d1804948561c4de29b07cf2bde4603aef87154f99019d6652',2,'OWNERSHIP_TRANSFER','vijaydurga507@gmail.com','jyothiboreddy1@gmail.com','d67d599165e8100d6b504f57192341c2974cd9ee4076442fbb3a444c385b73df','a611e5ce1f035aad91a61a45479d0955f3ff2bec86b7d736f57d82cc35ea660b','975d2365037cb661da1fb4259bf3fa8fcb61e1997dd21a78a1f31deba0964807','Confirmed (local demo ledger)','2026-12-02T10:11:48+00:00');
INSERT INTO "transactions" VALUES(4,'0x03787d48f6b48abe2361a8d2f59632933a30f5f0759e91a5d871b06d78dd02ab',2,'OWNERSHIP_TRANSFER','jyothiboreddy1@gmail.com','sweetysaroj83@gmail.com','452395bcdbc3d521e3591987de2ae1d87ca523627b2557dad53004ffb889d47c','975d2365037cb661da1fb4259bf3fa8fcb61e1997dd21a78a1f31deba0964807','b85089fe4977ce02e9a4c9dab74ed75c1c66e5003425d79928615cd0a5f8eba5','Confirmed (local demo ledger)','2026-12-03T08:30:03+00:00');
INSERT INTO "transactions" VALUES(5,'0x71caec0941607af6e1e1ff270d8e8f1a827b55c8eb3a2fa2bb58535f6f1ccf7c',2,'OWNERSHIP_TRANSFER','sweetysaroj83@gmail.com','vijaydurga507@gmail.com','8d9841a349840ece4e3c1cf29813d65840fc0c1198d511082fe438e1097cef46','b85089fe4977ce02e9a4c9dab74ed75c1c66e5003425d79928615cd0a5f8eba5','d4959f80ea859b1495abed021f48255e6502fcec0d207f133bf74d1cad14bf32','Confirmed (local demo ledger)','2026-12-03T10:00:21+00:00');
CREATE TABLE transfer_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            land_id INTEGER NOT NULL,
            from_owner INTEGER NOT NULL,
            to_email TEXT NOT NULL,
            note TEXT,
            status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT NOT NULL,
            FOREIGN KEY(land_id) REFERENCES lands(id)
        );
INSERT INTO "transfer_requests" VALUES(1,2,2,'jyothiboreddy1@gmail.com','Sell','Approved','2026-12-02T10:10:52+00:00');
INSERT INTO "transfer_requests" VALUES(2,2,3,'sweetysaroj83@gmail.com','','Approved','2026-12-03T08:29:34+00:00');
INSERT INTO "transfer_requests" VALUES(3,2,4,'vijaydurga507@gmail.com','','Approved','2026-12-03T09:59:54+00:00');
CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            created_at TEXT NOT NULL
        );
INSERT INTO "users" VALUES(1,'Demo Administrator','admin@landchain.local','scrypt:32768:8:1$iZvbewkrRBbuwoR9$99fa455b7c8b66c15134742cfc4dd3b672702ed27bea9f0d5165f8b47c6b02e259dd6f3ec9d2ab7999ea11cc85e6208f0a30b881a7430e79611d88b0939aabf5','admin','2026-12-02T09:51:20+00:00');
INSERT INTO "users" VALUES(2,'Vijay Reddy','vijaydurga507@gmail.com','scrypt:32768:8:1$laQdkO9JxIuJ7RtC$c0f7dd7dcfce2a8dff42632595d67c0a364b199c7e5c0def1a39e6cdea8419d71d2486dd39ef0f2913bcdb7a4fda7d393ac2fa16f0ccbd587ac7e169a9e98f26','user','2026-12-02T10:06:01+00:00');
INSERT INTO "users" VALUES(3,'Jyothi boreddy','jyothiboreddy1@gmail.com','scrypt:32768:8:1$4l3LqhJ0hUkg8AnJ$1bbbe1bb6505decc4d7f83c60693ca37f14af3261d19515ef9838e902ae65c078871f01b73bd26eae9ec5de2025d1f63d7129d91b30fe2f8e16f2a2e8b6d0f61','user','2026-12-02T10:09:52+00:00');
INSERT INTO "users" VALUES(4,'Y SAROJ SWEETY','sweetysaroj83@gmail.com','scrypt:32768:8:1$1eJR3mqb8WwsljmU$0a0f9efb0e9941c9df476c7753787b8f095f3b08eacff27a82df6f02f37151b11e529cea77c0b0098d232153a450f9d4bf74a08d7be89fc3286a8db9560aa866','user','2026-12-03T08:28:36+00:00');
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('users',4);
INSERT INTO "sqlite_sequence" VALUES('lands',2);
INSERT INTO "sqlite_sequence" VALUES('transactions',5);
INSERT INTO "sqlite_sequence" VALUES('transfer_requests',3);
COMMIT;
