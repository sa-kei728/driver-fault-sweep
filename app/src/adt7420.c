/* The temperature sensor ADT7420. docs/requirements.md lists its scenarios and its normal checks. */

#include <errno.h>

#include <zephyr/drivers/emul_sensor.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/dsp/types.h>
#include <zephyr/sys/util.h>

#include "adt7420.h"
#include "adt7420_emul.h"
#include "scenario.h"
#include "temperature.h"

#define ADT7420 EMUL_DT_GET(DT_NODELABEL(adt7420))
/* The device has a resolution of 13 bits, as Zephyr sets it when the devicetree says nothing. */
#define STEP_MICRO 62500
/* The data sheet gives this range. The emulator would also take others. */
#define LOWEST     MICRO(-40)
#define HIGHEST    MICRO(150)
/* 2 to the power of this is the first whole number above the range. */
#define Q31_SHIFT  8

static int set_temperature(const struct emul *emul, int64_t micro)
{
	const struct sensor_chan_spec channel = {.chan_type = SENSOR_CHAN_AMBIENT_TEMP, .chan_idx = 0};
	q31_t value;

	if (micro % STEP_MICRO != 0 || !IN_RANGE(micro, LOWEST, HIGHEST)) {
		return -ERANGE;
	}
	value = (q31_t)(micro * (1LL << (31 - Q31_SHIFT)) / MICRO(1));
	return emul_sensor_backend_set_channel(emul, channel, &value, Q31_SHIFT);
}

static uint32_t configuration(const struct emul *emul)
{
	uint8_t value = 0;

	adt7420_emul_get_reg(emul, ADT7420_REG_CONFIG, &value);
	return value;
}

static int prepare(const struct emul *emul)
{
	return temperature_prepare(emul, set_temperature);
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
	adt7420_emul_set_reg(emul, ADT7420_REG_CONFIG, &(const uint8_t){0});
	return result;
}

static int check(const struct emul *emul)
{
	return temperature_check(emul, set_temperature);
}

static const struct scenario scenarios[] = {
	{
		.name = "SC-5",
		.emul = ADT7420,
		.prepare = prepare,
		.operate = temperature_fetch,
		.value = temperature_value,
		.state = configuration,
		.expected_micro = SECOND_TEMPERATURE,
		.restores_state = false,
		.check = check,
		.checked_micro = THIRD_TEMPERATURE,
	},
	/* Neither a suspend nor a resume reads the temperature, so the driver still gives the first one. */
	{
		.name = "SC-6",
		.emul = ADT7420,
		.prepare = prepare,
		.operate = temperature_suspend,
		.value = temperature_value,
		.state = configuration,
		.expected_micro = FIRST_TEMPERATURE,
		.restores_state = false,
		.check = check,
		.checked_micro = THIRD_TEMPERATURE,
	},
	{
		.name = "SC-7",
		.emul = ADT7420,
		.prepare = prepare_resume,
		.operate = temperature_resume,
		.value = temperature_value,
		.state = configuration,
		.expected_micro = FIRST_TEMPERATURE,
		.restores_state = true,
		.check = check,
		.checked_micro = THIRD_TEMPERATURE,
	},
};

/* Both ends of the range, zero, and a fraction on each side of it. */
static const int64_t values[] = {LOWEST, MICRO(-10.5), 0, MICRO(25.5), HIGHEST};

static const struct normal_check checks[] = {
	{
		.name = "NC-2",
		.emul = ADT7420,
		.step_micro = STEP_MICRO,
		.values_micro = values,
		.value_count = ARRAY_SIZE(values),
		.set = set_temperature,
		.read = temperature_read,
	},
};

const struct part adt7420_part = {
	.scenarios = scenarios,
	.scenario_count = ARRAY_SIZE(scenarios),
	.checks = checks,
	.check_count = ARRAY_SIZE(checks),
};
