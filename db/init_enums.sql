DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'vehicle_class') THEN
        CREATE TYPE vehicle_class AS ENUM (
            'two_wheeler', 'car_jeep_van', 'lcv', 'bus_truck',
            'hcv_mav', 'oversized', 'exempt_other', 'unknown', 'three_axle'
        );
    END IF;
END $$;

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'tolling_type') THEN
        CREATE TYPE tolling_type AS ENUM ('open', 'closed');
    END IF;
END $$;

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'identification_method') THEN
        CREATE TYPE identification_method AS ENUM (
            'anpr_only', 'rfid_only', 'hybrid_agreed',
            'hybrid_rfid_primary', 'hybrid_anpr_primary', 'manual', 'unresolved'
        );
    END IF;
END $$;

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'payment_status') THEN
        CREATE TYPE payment_status AS ENUM ('paid', 'pending', 'failed', 'waived', 'disputed');
    END IF;
END $$;

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'trip_status') THEN
        CREATE TYPE trip_status AS ENUM ('in_progress', 'completed', 'abandoned');
    END IF;
END $$;

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'exception_type') THEN
        CREATE TYPE exception_type AS ENUM (
            'low_confidence_plate', 'tag_mismatch', 'no_identification',
            'tag_not_found', 'policy_violation', 'device_fault'
        );
    END IF;
END $$;

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'device_type') THEN
        CREATE TYPE device_type AS ENUM ('camera_front', 'camera_rear', 'rfid_reader', 'barrier');
    END IF;
END $$;

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'device_status') THEN
        CREATE TYPE device_status AS ENUM ('online', 'degraded', 'offline');
    END IF;
END $$;

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'user_role') THEN
        CREATE TYPE user_role AS ENUM ('admin', 'operator', 'auditor', 'viewer');
    END IF;
END $$;