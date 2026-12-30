/* The temperature sensor ADT7420. docs/requirements.md lists its scenarios and its normal checks. */

#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/sensor.h>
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

static int set_temperature(const struct emul *emul, int64_t micro)
{
	static const struct temperature_range range = {.lowest = LOWEST, .highest = HIGHEST, .step = STEP_MICRO};

	return temperature_set_channel(emul, micro, &range);
}

static int read_configuration(const struct emul *emul, const struct area *area, uint8_t *bytes)
{
	adt7420_emul_get_reg(emul, area->address, bytes);
	return 0;
}

static const struct area configuration_area = {.address = ADT7420_REG_CONFIG, .length = 1};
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
		.state = &configuration,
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
		.state = &configuration,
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
		.state = &configuration,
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
