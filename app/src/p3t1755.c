/* The scenarios of the temperature sensor P3T1755. docs/requirements.md lists them. */

#include <errno.h>

#include <zephyr/device.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/pm/device.h>
#include <zephyr/sys/util.h>

#include "p3t1755_emul.h"
#include "scenario.h"

/* The register of the device counts in steps of 0.0625 degrees Celsius. */
#define DEGREES(celsius) ((celsius) * 16)
#define MICRO(celsius)   ((int64_t)(celsius) * 1000000)

#define FIRST_TEMPERATURE  20
#define SECOND_TEMPERATURE 30
#define THIRD_TEMPERATURE  40

static int read_temperature(const struct emul *emul)
{
	return sensor_sample_fetch(emul->dev);
}

static int resume(const struct emul *emul)
{
	return pm_device_action_run(emul->dev, PM_DEVICE_ACTION_RESUME);
}

static int temperature(const struct emul *emul, int64_t *micro)
{
	struct sensor_value value;
	int result = sensor_channel_get(emul->dev, SENSOR_CHAN_AMBIENT_TEMP, &value);

	*micro = sensor_value_to_micro(&value);
	return result;
}

static uint32_t configuration(const struct emul *emul)
{
	return p3t1755_emul_get_config(emul);
}

/* Reads once, so that an old value differs from the one that the operation should read. */
static int prepare_read(const struct emul *emul)
{
	int64_t micro;
	int result;

	if (!device_is_ready(emul->dev)) {
		return -ENODEV;
	}
	p3t1755_emul_set_temperature(emul, DEGREES(FIRST_TEMPERATURE));
	result = read_temperature(emul);
	if (result == 0) {
		result = temperature(emul, &micro);
	}
	if (result == 0 && micro != MICRO(FIRST_TEMPERATURE)) {
		result = -EBADMSG;
	}
	p3t1755_emul_set_temperature(emul, DEGREES(SECOND_TEMPERATURE));
	return result;
}

static int prepare_resume(const struct emul *emul)
{
	int result = prepare_read(emul);

	if (result == 0) {
		result = pm_device_action_run(emul->dev, PM_DEVICE_ACTION_SUSPEND);
	}
	/*
	 * As if the device had lost its power. Otherwise the configuration already has the value that the
	 * driver writes, and nobody could see whether the write arrived.
	 */
	p3t1755_emul_set_config(emul, 0);
	return result;
}

/* Another temperature than before, because a driver that only gives its old value would pass otherwise. */
static int read_third_temperature(const struct emul *emul)
{
	p3t1755_emul_set_temperature(emul, DEGREES(THIRD_TEMPERATURE));
	return read_temperature(emul);
}

/* A resume does not read the temperature, so the driver still gives the first one after it. */
#define READ(_name, _alias)                                                                                            \
	{                                                                                                              \
		.name = _name, .emul = EMUL_DT_GET(DT_ALIAS(_alias)), .prepare = prepare_read,                         \
		.operate = read_temperature, .value = temperature, .state = configuration,                             \
		.expected_micro = MICRO(SECOND_TEMPERATURE), .restores_state = false,                                  \
		.check = read_third_temperature, .checked_micro = MICRO(THIRD_TEMPERATURE),                            \
	}
#define RESUME(_name, _alias)                                                                                          \
	{                                                                                                              \
		.name = _name, .emul = EMUL_DT_GET(DT_ALIAS(_alias)), .prepare = prepare_resume, .operate = resume,    \
		.value = temperature, .state = configuration, .expected_micro = MICRO(FIRST_TEMPERATURE),              \
		.restores_state = true, .check = read_third_temperature,                                               \
		.checked_micro = MICRO(THIRD_TEMPERATURE),                                                             \
	}

const struct scenario scenarios[] = {
	READ("SC-1", p3t1755),
	READ("SC-2", p3t1755_oneshot),
	RESUME("SC-3", p3t1755),
	RESUME("SC-4", p3t1755_oneshot),
};
const size_t scenario_count = ARRAY_SIZE(scenarios);
