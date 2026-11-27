#include "storemeta.h"
#include <cassert>
#include <iostream>
int main() {
    assert(coopstore::Crc32("", 0) == 0u);
    assert(coopstore::Crc32("123456789", 9) == 0xcbf43926u);
    coopstore::MetaLine input;
    input.worldId = "test-world";
    input.squadSid = "test-squad";
    input.factionName = "test-faction";
    input.owner = 1;
    input.seq = 42;
    std::string encoded;
    assert(coopstore::MetaEncodeV7(input, &encoded));
    coopstore::MetaLine output;
    assert(coopstore::MetaParse(encoded, &output));
    assert(output.worldId == input.worldId && output.squadSid == input.squadSid);
    assert(output.owner == input.owner && output.seq == input.seq);
    std::cout << "Native metadata smoke tests passed" << std::endl;
}
