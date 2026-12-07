INSERT INTO customers (id, full_name, email, phone, created_at) VALUES
    (1, 'Tatenda Moyo',        'tatenda.moyo@example.com',        '+263770000001', NOW() - INTERVAL '90 days'),
    (2, 'Rumbidzai Chikwanda', 'rumbidzai.chikwanda@example.com', '+263770000002', NOW() - INTERVAL '75 days'),
    (3, 'Farai Ndlovu',        'farai.ndlovu@example.com',        '+263770000003', NOW() - INTERVAL '60 days'),
    (4, 'Chiedza Mutasa',      'chiedza.mutasa@example.com',      '+263770000004', NOW() - INTERVAL '20 days')
ON CONFLICT (id) DO NOTHING;

INSERT INTO recipients (id, customer_id, full_name, phone, country, created_at) VALUES
    (1, 1, 'Nyasha Moyo',    '+263770000101', 'Zimbabwe',     NOW() - INTERVAL '85 days'),
    (2, 1, 'Tendai Sibanda', '+27820000102',  'South Africa', NOW() - INTERVAL '80 days'),
    (3, 2, 'Kudzai Ncube',   '+263770000103', 'Zimbabwe',     NOW() - INTERVAL '70 days'),
    (4, 3, 'Tariro Dube',    '+263770000104', 'Zimbabwe',     NOW() - INTERVAL '55 days'),
    (5, 4, 'Tinashe Gumbo',  '+263770000105', 'Zimbabwe',     NOW() - INTERVAL '15 days')
ON CONFLICT (id) DO NOTHING;

INSERT INTO transfers (id, customer_id, recipient_id, amount, fee, total, status, created_at) VALUES
    (1,  1, 1,  100.00,  3.00,  103.00, 'PAID',      DATE_TRUNC('month', NOW()) + INTERVAL '1 hour'),
    (2,  1, 2,  250.00,  7.50,  257.50, 'PAID',      DATE_TRUNC('month', NOW()) + INTERVAL '2 hours'),
    (3,  1, 1,   50.00,  2.00,   52.00, 'PENDING',   NOW() - INTERVAL '3 hours'),
    (4,  1, 2,   10.00,  2.00,   12.00, 'CANCELLED', DATE_TRUNC('month', NOW()) + INTERVAL '3 hours'),
    (5,  1, 1,  400.00, 12.00,  412.00, 'PAID',      DATE_TRUNC('month', NOW()) - INTERVAL '15 days'),
    (6,  2, 3,  600.00, 18.00,  618.00, 'PAID',      DATE_TRUNC('month', NOW()) + INTERVAL '90 minutes'),
    (7,  2, 3,   66.67,  2.00,   68.67, 'PENDING',   NOW() - INTERVAL '5 hours'),
    (8,  2, 3,  150.00,  4.50,  154.50, 'FAILED',    DATE_TRUNC('month', NOW()) + INTERVAL '4 hours'),
    (9,  2, 3,   80.00,  2.40,   82.40, 'PENDING',   NOW() - INTERVAL '20 minutes'),
    (10, 3, 4, 1000.00, 30.00, 1030.00, 'PAID',      DATE_TRUNC('month', NOW()) + INTERVAL '30 minutes'),
    (11, 3, 4,  120.00,  3.60,  123.60, 'PENDING',   NOW() - INTERVAL '2 hours'),
    (12, 3, 4,  300.00,  9.00,  309.00, 'PAID',      DATE_TRUNC('month', NOW()) - INTERVAL '40 days')
ON CONFLICT (id) DO NOTHING;

SELECT setval(pg_get_serial_sequence('customers', 'id'), COALESCE((SELECT MAX(id) FROM customers), 1));
SELECT setval(pg_get_serial_sequence('recipients', 'id'), COALESCE((SELECT MAX(id) FROM recipients), 1));
SELECT setval(pg_get_serial_sequence('transfers', 'id'), COALESCE((SELECT MAX(id) FROM transfers), 1));
