#include <errno.h>
#include <limits.h>
#include <arpa/inet.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <unistd.h>

static int parse_number(const char *text, long max) {
  char *end;
  errno = 0;
  long value = strtol(text, &end, 10);
  if (errno || end == text || *end != '\0' || value < 1 || value > max) {
    fprintf(stderr, "Invalid numeric argument: %s\n", text);
    exit(EXIT_FAILURE);
  }
  return (int)value;
}

int main(int argc, char **argv) {
  int sockfd;
  ssize_t n;
  struct sockaddr_in servaddr;

  if (argc != 4) {
    fprintf(stderr, "Usage: %s <IP> <port> <bufsize>\n", argv[0]);
    exit(1);
  }
  int port = parse_number(argv[2], 65535);
  int bufsize = parse_number(argv[3], 65507);
  char *sendline = malloc((size_t)bufsize);
  char *recvline = malloc((size_t)bufsize + 1);
  if (sendline == NULL || recvline == NULL) {
    perror("malloc");
    exit(1);
  }

  memset(&servaddr, 0, sizeof(servaddr));
  servaddr.sin_family = AF_INET;
  servaddr.sin_port = htons(port);

  if (inet_pton(AF_INET, argv[1], &servaddr.sin_addr) != 1) {
    fprintf(stderr, "inet_pton problem\n");
    exit(1);
  }
  if ((sockfd = socket(AF_INET, SOCK_DGRAM, 0)) < 0) {
    perror("socket problem");
    exit(1);
  }

  write(1, "Enter string\n", 13);

  while ((n = read(0, sendline, bufsize)) > 0) {
    if (sendto(sockfd, sendline, n, 0, (struct sockaddr *)&servaddr,
               sizeof(servaddr)) == -1) {
      perror("sendto problem");
      exit(1);
    }

    if ((n = recvfrom(sockfd, recvline, bufsize, 0, NULL, NULL)) == -1) {
      perror("recvfrom problem");
      exit(1);
    }
    recvline[n] = '\0';

    printf("REPLY FROM SERVER= %s\n", recvline);
  }
  if (n < 0) {
    perror("read");
    exit(1);
  }
  close(sockfd);
  free(sendline);
  free(recvline);
  return 0;
}
