-- Seed data for testing

-- Insert test users
INSERT INTO users (id, email, name, phone, is_active, profile) VALUES
  ('11111111-1111-1111-1111-111111111111', 'john.doe@example.com', 'John Doe', '+1-555-0101', true, '{"preferences": "morning slots"}'),
  ('22222222-2222-2222-2222-222222222222', 'jane.smith@example.com', 'Jane Smith', '+1-555-0102', true, '{"preferences": "afternoon slots"}'),
  ('33333333-3333-3333-3333-333333333333', 'bob.wilson@example.com', 'Bob Wilson', '+1-555-0103', true, '{}');

-- Insert test contractors
INSERT INTO contractor (id, name, company_name, location, address, rating, meta) VALUES
  ('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', 'Mike Johnson', 'Johnson Plumbing & Remodeling', 'New York', '123 Main St, New York, NY 10001', 4.8, '{"years_experience": 15}'),
  ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', 'Sarah Lee', 'Lee Electric & Kitchen Design', 'Los Angeles', '456 Oak Ave, Los Angeles, CA 90001', 4.9, '{"years_experience": 10}'),
  ('cccccccc-cccc-cccc-cccc-cccccccccccc', 'Tom Brown', 'Brown Roofing & Exterior', 'Chicago', '789 Pine Rd, Chicago, IL 60601', 4.7, '{"years_experience": 12}'),
  ('dddddddd-dddd-dddd-dddd-dddddddddddd', 'Lisa Davis', 'Davis Flooring & Painting', 'New York', '321 Elm St, New York, NY 10002', 4.6, '{"years_experience": 8}');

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
  ('electrical', 'Electrical', 'trades', '{"typical_duration_hours": 4}');

-- Link contractors to specializations with hourly rates
INSERT INTO contractor_specialization (contractor_id, specialization_id, hourly_rate) VALUES
  ('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', 'plumbing', 85.00),
  ('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', 'bathroom-remodeling', 95.00),
  ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', 'electrical', 95.00),
  ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', 'kitchen-remodeling', 105.00),
  ('cccccccc-cccc-cccc-cccc-cccccccccccc', 'roofing', 110.00),
  ('cccccccc-cccc-cccc-cccc-cccccccccccc', 'exterior-work', 100.00),
  ('dddddddd-dddd-dddd-dddd-dddddddddddd', 'flooring', 75.00),
  ('dddddddd-dddd-dddd-dddd-dddddddddddd', 'indoor-painting', 65.00),
  ('dddddddd-dddd-dddd-dddd-dddddddddddd', 'deck-building', 85.00);
