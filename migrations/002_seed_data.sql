-- Seed data for testing

-- Insert test users
INSERT INTO users (id, email, name, phone, is_active, profile) VALUES
  ('11111111-1111-1111-1111-111111111111', 'john.doe@example.com', 'John Doe', '+1-555-0101', true, '{"preferences": "morning slots"}'),
  ('22222222-2222-2222-2222-222222222222', 'jane.smith@example.com', 'Jane Smith', '+1-555-0102', true, '{"preferences": "afternoon slots"}'),
  ('33333333-3333-3333-3333-333333333333', 'bob.wilson@example.com', 'Bob Wilson', '+1-555-0103', true, '{}')
ON CONFLICT (id) DO NOTHING;

TRUNCATE TABLE contractor_specialization RESTART IDENTITY CASCADE;
TRUNCATE TABLE contractor RESTART IDENTITY CASCADE;

-- Insert updated contractor roster
INSERT INTO contractor (id, name, company_name, location, address, rating, meta) VALUES
  ('10101010-aaaa-4ccc-aaaa-aaaaaaaaaaa1', 'Daniel Kim', 'Kim Electrical Pros', 'Austin', '100 Congress Ave, Austin, TX 78701', 4.9, '{"years_experience": 14, "services": ["electrical", "kitchen"]}'),
  ('20202020-bbbb-4ddd-bbbb-bbbbbbbbbbb2', 'Priya Patel', 'ATX Home Services', 'Austin', '200 E 6th St, Austin, TX 78701', 4.8, '{"years_experience": 9, "services": ["plumbing", "electrical"]}'),
  ('30303030-cccc-4eee-cccc-ccccccccccc3', 'Miguel Ramirez', 'Ramirez Home Solutions', 'San Antonio', '350 Market St, San Antonio, TX 78205', 4.7, '{"years_experience": 11, "bilingual": true}'),
  ('40404040-dddd-4fff-dddd-ddddddddddd4', 'Olivia Brown', 'Brown Plumbing & Bath', 'New York', '123 Main St, New York, NY 10001', 4.8, '{"years_experience": 12, "certifications": ["Master Plumber"]}'),
  ('50505050-eeee-4000-eeee-eeeeeeeeeee5', 'Ethan Chen', 'Skyline Roofing', 'Chicago', '789 Pine Rd, Chicago, IL 60601', 4.6, '{"years_experience": 13, "insurance": "full"}'),
  ('60606060-ffff-4111-ffff-fffffffffff6', 'Grace Park', 'Northwest Remodelers', 'Seattle', '1400 3rd Ave, Seattle, WA 98101', 4.7, '{"years_experience": 10, "services": ["remodeling", "painting"]}'),
  ('70707070-aaaa-4222-aaaa-aaaaaaaaaaa7', 'Hannah Wright', 'Mile High Exterior Co.', 'Denver', '500 17th St, Denver, CO 80202', 4.5, '{"years_experience": 8, "services": ["exterior", "roofing"]}'),
  ('80808080-bbbb-4333-bbbb-bbbbbbbbbbb8', 'Carlos Santos', 'Sunshine Home Repair', 'Miami', '2600 Biscayne Blvd, Miami, FL 33137', 4.4, '{"years_experience": 9, "languages": ["en", "es"]}'),
  ('90909090-cccc-4444-cccc-ccccccccccc9', 'Sophia Martinez', 'Boston Home Renovations', 'Boston', '85 Cambridge St, Boston, MA 02114', 4.8, '{"years_experience": 15, "certifications": ["LEED"]}'),
  ('a0a0a0a0-dddd-4555-dddd-ddddddddddda', 'Liam O''Connor', 'Desert Decks & Exteriors', 'Phoenix', '100 N Central Ave, Phoenix, AZ 85004', 4.5, '{"years_experience": 7, "services": ["deck", "exterior"]}');

-- Insert specializations (based on provided categories)
INSERT INTO specializations (id, title, category, default_params) VALUES
  ('kitchen-remodeling', 'Kitchen Remodeling', 'remodeling', '{"typical_duration_hours": 40}'),
  ('bathroom-remodeling', 'Bathroom Remodeling', 'remodeling', '{"typical_duration_hours": 32}'),
  ('basement-finishing', 'Basement Finishing', 'remodeling', '{"typical_duration_hours": 80}'),
  ('exterior-work', 'Exterior Work', 'exterior', '{"typical_duration_hours": 24}'),
  ('indoor-painting', 'Indoor Painting', 'painting', '{"typical_duration_hours": 16}'),
  ('stone-veneer', 'Stone Veneer', 'exterior', '{"typical_duration_hours": 20}'),
  ('deck-building', 'Deck Building', 'exterior', '{"typical_duration_hours": 48}'),
  ('flip-rehab', 'Flip & Rehab', 'remodeling', '{"typical_duration_hours": 160}'),
  ('flooring', 'Flooring', 'interior', '{"typical_duration_hours": 24}'),
  ('roofing', 'Roofing', 'exterior', '{"typical_duration_hours": 16}'),
  ('plumbing', 'Plumbing', 'trades', '{"typical_duration_hours": 4}'),
  ('electrical', 'Electrical', 'trades', '{"typical_duration_hours": 4}')
ON CONFLICT (id) DO NOTHING;

-- Link contractors to specializations with hourly rates
INSERT INTO contractor_specialization (contractor_id, specialization_id, hourly_rate) VALUES
  ('10101010-aaaa-4ccc-aaaa-aaaaaaaaaaa1', 'electrical', 110.00),
  ('10101010-aaaa-4ccc-aaaa-aaaaaaaaaaa1', 'kitchen-remodeling', 125.00),
  ('10101010-aaaa-4ccc-aaaa-aaaaaaaaaaa1', 'indoor-painting', 80.00),
  ('20202020-bbbb-4ddd-bbbb-bbbbbbbbbbb2', 'electrical', 105.00),
  ('20202020-bbbb-4ddd-bbbb-bbbbbbbbbbb2', 'plumbing', 92.00),
  ('20202020-bbbb-4ddd-bbbb-bbbbbbbbbbb2', 'bathroom-remodeling', 118.00),
  ('30303030-cccc-4eee-cccc-ccccccccccc3', 'electrical', 102.00),
  ('30303030-cccc-4eee-cccc-ccccccccccc3', 'stone-veneer', 96.00),
  ('30303030-cccc-4eee-cccc-ccccccccccc3', 'deck-building', 112.00),
  ('40404040-dddd-4fff-dddd-ddddddddddd4', 'plumbing', 88.00),
  ('40404040-dddd-4fff-dddd-ddddddddddd4', 'bathroom-remodeling', 120.00),
  ('40404040-dddd-4fff-dddd-ddddddddddd4', 'flooring', 78.00),
  ('50505050-eeee-4000-eeee-eeeeeeeeeee5', 'roofing', 115.00),
  ('50505050-eeee-4000-eeee-eeeeeeeeeee5', 'exterior-work', 105.00),
  ('50505050-eeee-4000-eeee-eeeeeeeeeee5', 'deck-building', 118.00),
  ('60606060-ffff-4111-ffff-fffffffffff6', 'basement-finishing', 130.00),
  ('60606060-ffff-4111-ffff-fffffffffff6', 'flip-rehab', 150.00),
  ('60606060-ffff-4111-ffff-fffffffffff6', 'indoor-painting', 82.00),
  ('70707070-aaaa-4222-aaaa-aaaaaaaaaaa7', 'exterior-work', 108.00),
  ('70707070-aaaa-4222-aaaa-aaaaaaaaaaa7', 'stone-veneer', 98.00),
  ('70707070-aaaa-4222-aaaa-aaaaaaaaaaa7', 'roofing', 112.00),
  ('80808080-bbbb-4333-bbbb-bbbbbbbbbbb8', 'plumbing', 86.00),
  ('80808080-bbbb-4333-bbbb-bbbbbbbbbbb8', 'flooring', 74.00),
  ('80808080-bbbb-4333-bbbb-bbbbbbbbbbb8', 'bathroom-remodeling', 110.00),
  ('90909090-cccc-4444-cccc-ccccccccccc9', 'kitchen-remodeling', 128.00),
  ('90909090-cccc-4444-cccc-ccccccccccc9', 'indoor-painting', 84.00),
  ('90909090-cccc-4444-cccc-ccccccccccc9', 'electrical', 108.00),
  ('a0a0a0a0-dddd-4555-dddd-ddddddddddda', 'deck-building', 120.00),
  ('a0a0a0a0-dddd-4555-dddd-ddddddddddda', 'exterior-work', 110.00),
  ('a0a0a0a0-dddd-4555-dddd-ddddddddddda', 'roofing', 113.00);
