#include "memory.h"

#include <errno.h>
#include <stdbool.h>
#include <string.h>

static uint8_t first_byte(size_t offset)
{
	return FIRST_BYTE(offset);
}

static uint8_t second_byte(size_t offset)
{
	return SECOND_BYTE(offset);
}

static uint8_t third_byte(size_t offset)
{
	return THIRD_BYTE(offset);
}

static void fill(const struct area *range, uint8_t (*content)(size_t offset), uint8_t *bytes)
{
	for (size_t i = 0; i < range->length; i++) {
		bytes[i] = content(range->address + i);
	}
}

static int set_all(const struct emul *emul, const struct memory *memory, uint8_t (*content)(size_t offset))
{
	static uint8_t bytes[AREA_MAX];

	fill(&(const struct area){.address = 0, .length = memory->size}, content, bytes);
	return memory->set(emul, 0, memory->size, bytes);
}

static int prepare(const struct emul *emul, const struct memory *memory, uint8_t (*content)(size_t offset))
{
	uint8_t byte = 0;
	int result;

	if (!device_is_ready(emul->dev)) {
		return -ENODEV;
	}
	result = set_all(emul, memory, content);
	if (result != 0) {
		return result;
	}
	result = memory->read(emul->dev, 0, sizeof(byte), &byte);
	if (result != 0) {
		return result;
	}
	return byte == content(0) ? 0 : -EILSEQ;
}

int memory_prepare_write(const struct emul *emul, const struct memory *memory)
{
	return prepare(emul, memory, first_byte);
}

int memory_prepare_read(const struct emul *emul, const struct memory *memory)
{
	return prepare(emul, memory, second_byte);
}

int memory_write_and_read(const struct emul *emul, const struct memory *memory, const struct area *range,
			  uint8_t *bytes)
{
	int result = memory->write(emul->dev, range->address, range->length, bytes);

	/* So that a driver that reads nothing does not seem to be right. */
	memset(bytes, 0, range->length);
	if (result != 0) {
		return result;
	}
	return memory->read(emul->dev, range->address, range->length, bytes);
}

int memory_check(const struct emul *emul, const struct memory *memory, const struct area *range, uint8_t *bytes)
{
	fill(range, third_byte, bytes);
	return memory_write_and_read(emul, memory, range, bytes);
}

int memory_prepare_range(const struct emul *emul, const struct memory *memory, const struct area *range,
			 uint8_t *bytes)
{
	if (!device_is_ready(emul->dev)) {
		return -ENODEV;
	}
	fill(range, second_byte, bytes);
	return set_all(emul, memory, first_byte);
}
