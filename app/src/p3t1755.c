/* The temperature sensor P3T1755. docs/requirements.md lists its scenarios and its normal checks. */

#include <errno.h>

#include <zephyr/sys/util.h>

#include "p3t1755.h"
#include "p3t1755_emul.h"
#include "p3t1755_part.h"
#include "p3t1755_timing.h"
#include "scenario.h"
#include "temperature.h"

static int to_steps(int64_t micro, int16_t *sample)
{
	int64_t steps = micro / P3T1755_AMBIENT_TEMP_STEP_MICRO;

	/* The emulator would cut off what the register has no bits for, and not say so. */
	if (micro % P3T1755_AMBIENT_TEMP_STEP_MICRO != 0 ||
	    !IN_RANGE(steps, P3T1755_AMBIENT_TEMP_MIN, P3T1755_AMBIENT_TEMP_MAX)) {
		return -ERANGE;
	}
	*sample = (int16_t)steps;
	return 0;
}

static int set_temperature(const struct emul *emul, int64_t micro)
{
	int16_t sample;
	int result = to_steps(micro, &sample);

	if (result == 0) {
		p3t1755_emul_set_temperature(emul, sample);
	}
	return result;
}

static int leave_temperature(const struct emul *emul, int64_t micro)
{
	int16_t sample;
	int result = to_steps(micro, &sample);

	if (result == 0) {
		p3t1755_leave_temperature(emul, sample);
	}
	return result;
}

static int read_configuration(const struct emul *emul, const struct area *area, uint8_t *bytes)
{
	ARG_UNUSED(area);
	bytes[0] = p3t1755_emul_get_config(emul);
	return 0;
}

static const struct area configuration_area = {.address = P3T1755_CONFIG_REG, .length = 1};
static const struct settings configuration = {
	.areas = &configuration_area, .area_count = 1, .read = read_configuration};

static int prepare(const struct emul *emul)
{
	return temperature_prepare(emul, set_temperature, FIRST_TEMPERATURE, SECOND_TEMPERATURE);
}

static int prepare_resume(const struct emul *emul)
{
	int result = prepare(emul);

	if (result == 0) {
		result = temperature_suspend(emul);
	}
	/*
	 * As if the device had lost its power. Otherwise the configuration already has the value that the
	 * driver writes, and nobody could see whether the write arrived.
	 */
	p3t1755_emul_set_config(emul, 0);
	return result;
}

static int check(const struct emul *emul)
{
	return temperature_check(emul, set_temperature);
}

/* A resume does not read the temperature, so the driver still gives the first one after it. */
#define READ(_name, _alias)                                                                                            \
	{                                                                                                              \
		.name = _name, .emul = EMUL_DT_GET(DT_ALIAS(_alias)), .prepare = prepare,                              \
		.operate = temperature_fetch, .value = temperature_value, .conversion = p3t1755_get_conversion,        \
		.state = &configuration,                                                                               \
		.expected_micro = SECOND_TEMPERATURE, .restores_state = false, .check = check,                         \
		.checked_micro = THIRD_TEMPERATURE,                                                                    \
	}
#define RESUME(_name, _alias)                                                                                          \
	{                                                                                                              \
		.name = _name, .emul = EMUL_DT_GET(DT_ALIAS(_alias)), .prepare = prepare_resume,                       \
		.operate = temperature_resume, .value = temperature_value, .conversion = p3t1755_get_conversion,       \
		.state = &configuration,                                                                               \
		.expected_micro = FIRST_TEMPERATURE, .restores_state = true, .check = check,                           \
		.checked_micro = THIRD_TEMPERATURE,                                                                    \
	}

static const struct scenario scenarios[] = {
	READ("SC-1", p3t1755),
	READ("SC-2", p3t1755_oneshot),
	RESUME("SC-3", p3t1755),
	RESUME("SC-4", p3t1755_oneshot),
};

/* Both ends of the register, zero, and a fraction on each side of it. */
static const int64_t values[] = {MICRO(-128), MICRO(-10.5), 0, MICRO(25.5), MICRO(127.9375)};

#define CHECK(_name, _alias)                                                                                           \
	{                                                                                                              \
		.name = _name, .emul = EMUL_DT_GET(DT_ALIAS(_alias)), .step_micro = P3T1755_AMBIENT_TEMP_STEP_MICRO,   \
		.values_micro = values, .value_count = ARRAY_SIZE(values), .set = set_temperature,                     \
		.leave = leave_temperature, .read = temperature_read, .conversion = p3t1755_get_conversion,            \
	}

static const struct normal_check checks[] = {
	CHECK("NC-1", p3t1755),
	CHECK("NC-6", p3t1755_oneshot),
};

const struct part p3t1755_part = {
	.scenarios = scenarios,
	.scenario_count = ARRAY_SIZE(scenarios),
	.checks = checks,
	.check_count = ARRAY_SIZE(checks),
};
