/*
 * The emulator of the P3T1755 that comes from its definition, over the bus and without the driver. The numbers here
 * are from the data sheet, and not from the definition, so that a wrong definition does not pass.
 */

#include <errno.h>

#include <zephyr/devicetree.h>
#include <zephyr/drivers/emul.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/kernel.h>
#include <zephyr/ztest.h>

#include "part_emul.h"

#define TEMPERATURE 0x00
#define CONFIGURATION 0x01
#define ONE_SHOT BIT(7)
#define SHUTDOWN BIT(0)

/* The two devices are alike. The driver has nothing to do with either while these tests run. */
static const struct emul *const emul = EMUL_DT_GET(DT_ALIAS(p3t1755_oneshot));
static const struct i2c_dt_spec bus = I2C_DT_SPEC_GET(DT_ALIAS(p3t1755_oneshot));

static void set_degrees(int degrees)
{
	part_emul_set_outside(emul, degrees * 16);
}

static void configure(uint8_t value)
{
	zassert_ok(i2c_reg_write_byte_dt(&bus, CONFIGURATION, value));
}

static void expect_degrees(int degrees)
{
	uint8_t bytes[2];

	zassert_ok(i2c_burst_read_dt(&bus, TEMPERATURE, bytes, sizeof(bytes)));
	zassert_equal(degrees * 256, (int16_t)(bytes[0] << 8 | bytes[1]));
}

/* In shutdown, with 10 degrees from the conversions before it. */
static void before(void *fixture)
{
	ARG_UNUSED(fixture);
	part_emul_reset(emul);
	set_degrees(10);
	expect_degrees(10);
	configure(SHUTDOWN);
}

ZTEST_SUITE(part_emul, NULL, NULL, before, NULL, NULL);

/* Covers: F08-4 */
ZTEST(part_emul, test_result_only_after_the_longest_time)
{
	set_degrees(-25);
	configure(ONE_SHOT | SHUTDOWN);
	k_sleep(K_USEC(11500));
	expect_degrees(10);
	k_sleep(K_USEC(1000));
	expect_degrees(-25);
}

/* Covers: F08-5 */
ZTEST(part_emul, test_result_is_what_it_is_at_the_end)
{
	set_degrees(20);
	configure(ONE_SHOT | SHUTDOWN);
	k_sleep(K_MSEC(5));
	set_degrees(30);
	k_sleep(K_MSEC(8));
	/* Too late for this conversion. */
	set_degrees(40);
	expect_degrees(30);
}

/* Covers: F08-6 */
ZTEST(part_emul, test_no_start_without_the_bit)
{
	set_degrees(20);
	configure(SHUTDOWN);
	k_sleep(K_MSEC(100));
	expect_degrees(10);
}

/* Covers: F08-6 */
ZTEST(part_emul, test_no_start_outside_of_shutdown)
{
	configure(ONE_SHOT);
	configure(SHUTDOWN);
	set_degrees(20);
	k_sleep(K_MSEC(100));
	expect_degrees(10);
}

ZTEST(part_emul, test_a_second_start_begins_again)
{
	set_degrees(20);
	configure(ONE_SHOT | SHUTDOWN);
	k_sleep(K_MSEC(8));
	configure(ONE_SHOT | SHUTDOWN);
	k_sleep(K_MSEC(8));
	expect_degrees(10);
	k_sleep(K_MSEC(5));
	expect_degrees(20);
}

/* Covers: F08-7 */
ZTEST(part_emul, test_continuous_conversion_needs_no_wait)
{
	configure(0);
	set_degrees(20);
	expect_degrees(20);
	set_degrees(-30);
	expect_degrees(-30);
}

/* Covers: F08-8 */
ZTEST(part_emul, test_the_bit_that_starts_reads_as_zero)
{
	uint8_t value;

	configure(ONE_SHOT | SHUTDOWN);
	zassert_ok(i2c_reg_read_byte_dt(&bus, CONFIGURATION, &value));
	zassert_equal(SHUTDOWN, value);
}

/* Covers: F08-9 */
ZTEST(part_emul, test_what_the_part_does_not_have)
{
	uint8_t bytes[2] = {0};

	zassert_equal(-EIO, i2c_burst_read_dt(&bus, 0x04, bytes, sizeof(bytes)));
	zassert_equal(-EIO, i2c_burst_write_dt(&bus, TEMPERATURE, bytes, sizeof(bytes)));
	expect_degrees(10);
}

ZTEST(part_emul, test_the_length_of_a_register)
{
	uint8_t bytes[2] = {0};

	zassert_equal(-EIO, i2c_burst_read_dt(&bus, TEMPERATURE, bytes, 1));
	zassert_equal(-EIO, i2c_burst_read_dt(&bus, CONFIGURATION, bytes, sizeof(bytes)));
	zassert_equal(-EIO, i2c_burst_write_dt(&bus, CONFIGURATION, bytes, sizeof(bytes)));
}
