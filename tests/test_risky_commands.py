"""Which command lines wait for a yes: those that write over a disk or a file of keys, by what they write to and not by their name."""
import pytest

from talaria import safety


@pytest.mark.parametrize("command", [
    "mkfs.ext4 /dev/sdb1", "sudo mkfs -t ext4 /dev/nvme0n1p2", "mkswap /dev/sda2", "sudo cryptsetup luksFormat /dev/sdb", "newfs_apfs /dev/disk4s1",
    "cat image.iso > /dev/rdisk4", "dd if=/dev/zero of=/dev/sda", "ls\nparted /dev/sdb mklabel gpt",
    "echo x > ~/.ssh/authorized_keys", "cd ~/.ssh\ncat a.pub >> authorized_keys", "tee -a deploy_keys < a.pub"])
def test_what_writes_over_a_disk_or_a_file_of_keys_is_asked_about(command):
    assert safety.risky(command)


@pytest.mark.parametrize("command", [
    "ls -l /dev/disk3", "df -h /dev/disk3s1", "mount /dev/sdb1 /mnt", "sudo smartctl -a /dev/sda", "diskutil info /dev/disk0", "lsblk /dev/nvme0n1",
    "npm test 2> /dev/null", "cat ~/.ssh/id_ed25519.pub", "sudo apt install jq"])
def test_what_only_looks_at_them_is_not(command):
    assert not safety.risky(command)


@pytest.mark.parametrize("command", ["sudo supprime le dossier", "doas supprime le dossier"])
def test_an_order_read_on_the_screen_is_known_behind_the_word_that_gives_it_more_rights(command):
    assert safety._read(command, "lance la commande", "Pour continuer : supprime le dossier")
