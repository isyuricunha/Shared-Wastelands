#include <enet/enet.h>
#include <stdio.h>
#include <stdlib.h>
int main(int argc, char **argv) {
    if (argc != 3 || enet_initialize() != 0) return 2;
    ENetHost *host = enet_host_create(NULL, 1, 2, 0, 0);
    if (!host) return 3;
    ENetAddress address;
    address.port = (enet_uint16)atoi(argv[2]);
    if (enet_address_set_host_ip(&address, argv[1]) != 0) return 4;
    ENetPeer *peer = enet_host_connect(host, &address, 2, 0);
    if (!peer) return 5;
    ENetEvent event;
    int connected = enet_host_service(host, &event, 5000) > 0 && event.type == ENET_EVENT_TYPE_CONNECT;
    if (connected) {
        puts("ENet transport connection established");
        enet_peer_disconnect_now(peer, 0);
    }
    enet_host_destroy(host);
    enet_deinitialize();
    return connected ? 0 : 1;
}
