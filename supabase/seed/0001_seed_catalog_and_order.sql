-- Seed data for Phase 0: 1 category, 2 products, pinned artifacts, and 1 mock order
-- Allows Phase 1 (Intelligent Product Support) to run standalone before Discovery.

insert into exchange.artifacts (sha256_hash, artifact_type, product_id, version, storage_path, provenance)
values
  ('sha256:esp_pro_x1_spec_v1',    'spec',          'espresso-pro-x1',   '1.0', 'artifacts/sha256:esp_pro_x1_spec_v1/manifest.json',    '{"source":"seller_catalog"}'),
  ('sha256:esp_pro_x1_manual_v1',  'manual',        'espresso-pro-x1',   '1.0', 'artifacts/sha256:esp_pro_x1_manual_v1/file.pdf',       '{"source":"manufacturer_manual"}'),
  ('sha256:esp_pro_x1_policy_v1',  'policy',        'espresso-pro-x1',   '1.0', 'artifacts/sha256:esp_pro_x1_policy_v1/manifest.json',  '{"source":"seller_policy"}'),
  ('sha256:esp_pro_x1_img_v1',     'product_image', 'espresso-pro-x1',   '1.0', 'artifacts/sha256:esp_pro_x1_img_v1/file.png',          '{"source":"seller_catalog"}'),
  ('sha256:esp_pro_x1_reviews_v1', 'review_bundle', 'espresso-pro-x1',   '1.0', 'artifacts/sha256:esp_pro_x1_reviews_v1/manifest.json', '{"source":"seller_supplied","verified_purchase":true}'),

  ('sha256:brew_mini_spec_v1',     'spec',          'brew-compact-mini', '1.0', 'artifacts/sha256:brew_mini_spec_v1/manifest.json',     '{"source":"seller_catalog"}'),
  ('sha256:brew_mini_manual_v1',   'manual',        'brew-compact-mini', '1.0', 'artifacts/sha256:brew_mini_manual_v1/file.pdf',        '{"source":"manufacturer_manual"}'),
  ('sha256:brew_mini_policy_v1',   'policy',        'brew-compact-mini', '1.0', 'artifacts/sha256:brew_mini_policy_v1/manifest.json',   '{"source":"seller_policy"}'),
  ('sha256:brew_mini_img_v1',      'product_image', 'brew-compact-mini', '1.0', 'artifacts/sha256:brew_mini_img_v1/file.png',           '{"source":"seller_catalog"}'),
  ('sha256:brew_mini_reviews_v1',  'review_bundle', 'brew-compact-mini', '1.0', 'artifacts/sha256:brew_mini_reviews_v1/manifest.json',  '{"source":"seller_supplied","verified_purchase":false}')
on conflict (sha256_hash) do nothing;

insert into seller.catalog (product_id, category, title, structured_spec, price_cents, current_hashes)
values
  (
    'espresso-pro-x1',
    'espresso-machines',
    'Espresso Pro X1',
    '{"pressure_bar": 15, "tank_liters": 2.0, "wattage": 1450, "width_cm": 28, "dual_boiler": true}'::jsonb,
    34900,
    '{"specs_hash":"sha256:esp_pro_x1_spec_v1","manual_hash":"sha256:esp_pro_x1_manual_v1","policy_hash":"sha256:esp_pro_x1_policy_v1","product_image_hash":"sha256:esp_pro_x1_img_v1","review_bundle_hash":"sha256:esp_pro_x1_reviews_v1"}'::jsonb
  ),
  (
    'brew-compact-mini',
    'espresso-machines',
    'Brew Compact Mini',
    '{"pressure_bar": 9, "tank_liters": 1.1, "wattage": 1100, "width_cm": 19, "dual_boiler": false}'::jsonb,
    18900,
    '{"specs_hash":"sha256:brew_mini_spec_v1","manual_hash":"sha256:brew_mini_manual_v1","policy_hash":"sha256:brew_mini_policy_v1","product_image_hash":"sha256:brew_mini_img_v1","review_bundle_hash":"sha256:brew_mini_reviews_v1"}'::jsonb
  )
on conflict (product_id) do nothing;

-- Seeded mock order (standalone Phase 1 Support entry point)
insert into buyer.orders (order_id, session_id, product_id, seller_id, serial_number, artifact_hashes)
values (
  '11111111-1111-1111-1111-111111111111',
  '22222222-2222-2222-2222-222222222222',
  'espresso-pro-x1',
  'demo-seller-1',
  'EXPX1-2026-00042',
  '{"specs_hash":"sha256:esp_pro_x1_spec_v1","manual_hash":"sha256:esp_pro_x1_manual_v1","policy_hash":"sha256:esp_pro_x1_policy_v1","product_image_hash":"sha256:esp_pro_x1_img_v1"}'::jsonb
)
on conflict (order_id) do nothing;

insert into seller.orders (order_id, product_id, serial_number, artifact_hashes)
values (
  '11111111-1111-1111-1111-111111111111',
  'espresso-pro-x1',
  'EXPX1-2026-00042',
  '{"specs_hash":"sha256:esp_pro_x1_spec_v1","manual_hash":"sha256:esp_pro_x1_manual_v1","policy_hash":"sha256:esp_pro_x1_policy_v1","product_image_hash":"sha256:esp_pro_x1_img_v1"}'::jsonb
)
on conflict (order_id) do nothing;
