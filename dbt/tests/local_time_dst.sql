with examples(local_time, expected) as (
  values (timestamp '2025-03-09 01:30:00', true),
         (timestamp '2025-03-09 02:30:00', false),
         (timestamp '2025-03-09 03:30:00', true),
         (timestamp '2025-11-02 01:30:00', false),
         (timestamp '2025-11-02 02:30:00', true)
)
select * from examples where {{ local_time_valid('local_time') }} <> expected
