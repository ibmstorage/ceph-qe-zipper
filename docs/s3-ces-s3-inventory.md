# ces_s3 → ceph-qe-zypper inventory

Reference suite: external `Downloads/ces_s3`. Status: `pending` until ported; `built` when a zypper test covers the behavior with validation; `gated` when implemented but skipped without env capability.

Validation rules: every built test must assert content/list/authz/config/error class and clean up (see [s3-test-coverage.md](s3-test-coverage.md)).

**Manual TC manuals** (commands / expected results / validation): [s3-test-cases/](s3-test-cases/README.md). Inventory rows mark *which* ces_s3 methods are covered; the manuals document *how* to run and validate each zypper TC by hand.

## test_mms3_accounts.py → `tests/s3/accounts/` (Phase 1) — 74 cases

| ces_s3 test | Status | zypper test | Validates | Gate |
|-------------|--------|-------------|-----------|------|
| `test_S3acc01_mms3_account_create_during_s3_service_stopped` | pending | — | TBD on port | none |
| `test_S3acc02_mms3_account_create_except_keys` | built | `test_account_create_list_delete_and_io` | create/list/keys IO hash/delete | none |
| `test_S3acc03_mms3_account_create_except_gid` | built | `test_account_create_missing_required_flags_rejected` | incomplete create rejected | none |
| `test_S3acc04_mms3_account_create_except_uid` | built | `test_account_create_missing_required_flags_rejected` | incomplete create rejected | none |
| `test_S3acc05_mms3_account_create_except_newbucketspath` | built | `test_account_create_missing_required_flags_rejected` | incomplete create rejected | none |
| `test_S3acc06_mms3_account_create_except_accountname` | pending | — | TBD on port | none |
| `test_S3acc07_mms3_account_create_only_accountname` | built | `test_account_create_missing_required_flags_rejected` | incomplete create rejected | none |
| `test_S3acc08_mms3_account_create_negative_gid` | built | `test_account_create_negative_uid_gid_rejected` | negative gid rejected | none |
| `test_S3acc09_mms3_account_create_negative_uid` | built | `test_account_create_negative_uid_gid_rejected` | negative uid rejected | none |
| `test_S3acc10_mms3_account_create_alphabettic_gid` | pending | — | TBD on port | none |
| `test_S3acc11_mms3_account_create_alphabettic_uid` | pending | — | TBD on port | none |
| `test_S3acc12_mms3_account_create_negative_uid_gid` | built | `test_account_create_negative_uid_gid_rejected` | negative uid+gid rejected | none |
| `test_S3acc13_mms3_account_create_invalid_option` | pending | — | TBD on port | none |
| `test_S3acc14_mms3_account_create_duplicate_account` | built | `test_account_create_duplicate_rejected` | duplicate create fails | none |
| `test_S3acc15_mms3_account_create_invalid_bucket_path` | built | `test_account_create_invalid_bucket_path_rejected` | invalid path rejected | none |
| `test_S3acc16_mms3_account_create_special_character_1` | pending | — | TBD on port | none |
| `test_S3acc17_mms3_account_create_special_character_2` | pending | — | TBD on port | none |
| `test_S3acc18_mms3_account_create_special_character_3` | pending | — | TBD on port | none |
| `test_S3acc19_mms3_account_create_special_character_4` | pending | — | TBD on port | none |
| `test_S3acc20_mms3_account_create_special_character_5` | pending | — | TBD on port | none |
| `test_S3acc21_mms3_account_create_special_character_6` | pending | — | TBD on port | none |
| `test_S3acc22_mms3_account_create_special_character_7` | pending | — | TBD on port | none |
| `test_S3acc23_mms3_account_delete_recreate` | built | `test_account_create_delete_recreate` | delete then recreate | none |
| `test_S3acc24_mms3_account_create_bucket_path_with_special_characters` | pending | — | TBD on port | none |
| `test_S3acc25_mms3_account_create_account_name_numeric` | pending | — | TBD on port | none |
| `test_S3acc26_mms3_account_create_account_name_alphabets` | pending | — | TBD on port | none |
| `test_S3acc27_mms3_account_list_empty` | pending | — | TBD on port | none |
| `test_S3acc28_mms3_account_list_S3_service_down` | pending | — | TBD on port | none |
| `test_S3acc29_mms3_account_list` | built | `test_account_create_list_delete_and_io` | list includes account | none |
| `test_S3acc30_mms3_account_list_with_account_name` | built | `test_account_create_list_delete_and_io` | list by name | none |
| `test_S3acc31_mms3_account_list_with_non_existent_account_name` | built | `test_account_list_nonexistent_rejected_or_empty` | missing account | none |
| `test_S3acc32_mms3_account_list_with_gid` | built | `test_account_list_by_uid_gid` | list uid:gid | none |
| `test_S3acc33_mms3_account_list_with_uid` | built | `test_account_list_by_uid_gid` | list uid:gid | none |
| `test_S3acc34_mms3_account_list_with_account_name_no_special_characters` | pending | — | TBD on port | none |
| `test_S3acc35_mms3_account_list_special_character_1` | pending | — | TBD on port | none |
| `test_S3acc36_mms3_account_list_special_character_2` | pending | — | TBD on port | none |
| `test_S3acc37_mms3_account_list_special_character_3` | pending | — | TBD on port | none |
| `test_S3acc38_mms3_account_list_special_character_4` | pending | — | TBD on port | none |
| `test_S3acc43_mms3_account_delete_basic` | built | `test_account_create_list_delete_and_io` | delete removes account | none |
| `test_S3acc44_mms3_account_delete_special_character_1` | pending | — | TBD on port | none |
| `test_S3acc45_mms3_account_delete_special_character_2` | pending | — | TBD on port | none |
| `test_S3acc46_mms3_account_delete_special_character_3` | pending | — | TBD on port | none |
| `test_S3acc47_mms3_account_delete_no_special_char` | pending | — | TBD on port | none |
| `test_S3acc49_mms3_account_basicIO_aws` | built | `test_account_create_list_delete_and_io` | put/get SHA-256 | none |
| `test_S3acc58_mms3_account_create_bucket_in_account` | built | `test_account_create_list_delete_and_io` | bucket under account + IO | none |
| `test_S3acc59_mms3_account_delete_bucket_in_place` | pending | — | TBD on port | none |
| `test_S3acc65_mms3_account_create_with_accesskey_invalid` | built | `test_account_create_invalid_access_key_rejected` | invalid key rejected | none |
| `test_S3acc66_mms3_account_create_with_accesskey_more_than_20chars` | pending | — | TBD on port | none |
| `test_S3acc68_mms3_account_create_with_accesskey_without_uppercase_characters` | pending | — | TBD on port | none |
| `test_S3acc69_mms3_account_create_with_accesskey_without_numbers` | pending | — | TBD on port | none |
| `test_S3acc70_mms3_account_create_bucket_mb_command` | pending | — | TBD on port | none |
| `test_S3acc71_mms3_account_create_bucket_s3api` | pending | — | TBD on port | none |
| `test_S3acc72_mms3_account_create_bucket_io_aws_cli` | pending | — | TBD on port | none |
| `test_S3acc73_mms3_account_bucket_IO_via_s3api` | pending | — | TBD on port | none |
| `test_S3acc74_mms3_account_create_bucket_io_aws_cli_parallel` | pending | — | TBD on port | none |
| `test_S3acc76_mms3_account_with_fspath_outside_gpfs` | built | `test_account_create_invalid_bucket_path_rejected` | non-GPFS path rejected | none |
| `test_S3acc78_mms3_account_update_accesskey_regular` | built | `test_account_update_access_and_secret_keys` | old key denied new works | none |
| `test_S3acc80_mms3_account_update_secretkey_regular` | built | `test_account_update_access_and_secret_keys` | old key denied new works | none |
| `test_S3acc83_mms3_account_update_newbucketspath_regular` | built | `test_account_update_new_buckets_path` | list shows new path | none |
| `test_S3acc100_mms3_account_create_with_username` | pending | — | TBD on port | none |
| `test_S3acc102_mms3_account_create_with_username_and_uid_negative` | pending | — | TBD on port | none |
| `test_S3acc103_mms3_account_create_with_username_list_combinations` | pending | — | TBD on port | none |
| `test_S3acc105_mms3_account_create_uid_gid_more_than_8_digits` | pending | — | TBD on port | none |
| `test_S3Aacc01_anonymous_account_create_with_uid_gid` | pending | — | TBD on port | none |
| `test_S3Aacc08_anonymous_account_create_with_new_buckets_path` | pending | — | TBD on port | none |
| `test_S3Aacc11_anonymous_account_create_with_invalid_uid_gid` | pending | — | TBD on port | none |
| `test_anonymous_account_create_without_required_params` | pending | — | TBD on port | none |
| `test_S3Aacc02_account_create_with_anonymous_name` | pending | — | TBD on port | none |
| `test_anonymous_account_create_with_user_name` | pending | — | TBD on port | none |
| `test_S3Aacc12_anonymous_account_create_with_non_existent_account_name` | pending | — | TBD on port | none |
| `test_S3Aacc20_anonymous_account_create_bucket_s3api_with_same_gid` | pending | — | TBD on port | none |
| `test_S3Aacc21_anonymous_account_create_bucket_s3api_with_different_gid` | pending | — | TBD on port | none |
| `test_anonymous_account_update` | pending | — | TBD on port | none |
| `test_anonymous_account_update_with_force` | pending | — | TBD on port | none |

## test_mms3_buckets.py → `tests/s3/buckets/ + policy/` (Phase 2) — 52 cases

| ces_s3 test | Status | zypper test | Validates | Gate |
|-------------|--------|-------------|-----------|------|
| `test_S3exp01_mms3_bucket_create_aphanumeric_name_IO_s3api` | pending | — | TBD on port | none |
| `test_S3exp02_mms3_bucket_create_invalid_fs_path` | pending | — | TBD on port | none |
| `test_S3exp03_mms3_bucket_create_capitalletters_name_IO_s3api` | pending | — | TBD on port | none |
| `test_S3exp04_mms3_bucket_create_local_fs_path` | pending | — | TBD on port | none |
| `test_S3exp05_mms3_bucket_create_numeric_name_IO_s3api` | pending | — | TBD on port | none |
| `test_S3exp06_mms3_bucket_create_specialchar_in_fs_path_IO_s3api` | pending | — | TBD on port | none |
| `test_S3exp07_mms3_bucket_create_specialchar_in_bucket_name_1` | pending | — | TBD on port | none |
| `test_S3exp08_mms3_bucket_create_specialchar_in_bucket_name_2` | pending | — | TBD on port | none |
| `test_S3exp09_mms3_bucket_create_specialchar_in_bucket_name_3` | pending | — | TBD on port | none |
| `test_S3exp10_mms3_bucket_create_specialchar_in_bucket_name_4` | pending | — | TBD on port | none |
| `test_S3exp11_mms3_bucket_create_with_space_in_bucket_name` | pending | — | TBD on port | none |
| `test_S3exp12_mms3_bucket_create_when_s3_service_stopped` | pending | — | TBD on port | none |
| `test_S3exp13_mms3_bucket_create_with_invalid_account_name` | pending | — | TBD on port | none |
| `test_S3exp14_mms3_bucket_create_with_existing_bucket_name` | pending | — | TBD on port | none |
| `test_S3exp15_mms3_bucket_create_second_bucket_with_same_FS_path_IO_s3api` | pending | — | TBD on port | none |
| `test_S3exp16_mms3_bucket_list_aphanumeric_name_IO_s3api` | pending | — | TBD on port | none |
| `test_S3exp17_mms3_bucket_list_regular_name_IO_s3api` | pending | — | TBD on port | none |
| `test_S3exp18_mms3_bucket_list_with_special_char_name_IO_s3api` | pending | — | TBD on port | none |
| `test_S3exp19_mms3_bucket_list_specialchar_in_fs_path_IO_s3api` | pending | — | TBD on port | none |
| `test_S3exp20_mms3_bucket_list_when_s3_service_stopped` | pending | — | TBD on port | none |
| `test_S3exp24_mms3_bucket_delete_account_with_out_bucket` | pending | — | TBD on port | none |
| `test_S3exp25_mms3_bucket_delete_non_existing_bucket` | pending | — | TBD on port | none |
| `test_S3exp26_mms3_bucket_create_IO_s3api_delete_bucket_when_object_present` | pending | — | TBD on port | none |
| `test_S3exp27_mms3_bucket_create_awscli_list_mms3_IO_s3api` | pending | — | TBD on port | none |
| `test_S3exp28_mms3_bucket_create_awscli_list_aws_cli_s3api` | pending | — | TBD on port | none |
| `test_S3exp29_mms3_bucket_create_awscli_IO_s3api` | pending | — | TBD on port | none |
| `test_S3exp33_mms3_bucket_create_two_buckets_simultaneousely` | pending | — | TBD on port | none |
| `test_S3exp34_mms3_bucket_create_mms3_delete_s3_cli` | pending | — | TBD on port | none |
| `test_S3exp35_mms3_copy_nested_directory_into_bucket` | pending | — | TBD on port | none |
| `test_S3exp37_mms3_delete_object_not_present_in_bucket` | pending | — | TBD on port | none |
| `test_S3exp38_mms3upload_to_non_existing_bucket` | pending | — | TBD on port | none |
| `test_S3exp39_mms3_bucket_create_unicode_name` | pending | — | TBD on port | none |
| `test_S3exp51_mms3_upload_3000_objects_in_to_bucket` | pending | — | TBD on port | none |
| `test_S3exp52_mms3_bucket_create_two_buckets_simultaneousely_2_accounts` | pending | — | TBD on port | none |
| `test_S3exp53_mms3_bucket_create_two_buckets_list_two_accounts` | pending | — | TBD on port | none |
| `test_S3exp57_mms3_bucket_create_mms3_delete_s3_cli_second_time` | pending | — | TBD on port | none |
| `test_S3exp58_mms3_bucket_create_mms3_delete_s3_rb_command_second_time` | pending | — | TBD on port | none |
| `test_tc59_S3pol01_put_bucket_policy_same_gid_different_uid` | pending | — | TBD on port | none |
| `test_tc60_S3pol02_put_bucket_policy_different_gid_different_uid` | pending | — | TBD on port | none |
| `test_tc61_S3pol03_put_bucket_policy_with_update_account_newbucketspath` | pending | — | TBD on port | none |
| `test_tc62_S3pol04_put_bucket_policy_with_update_bucket_filesystempath` | pending | — | TBD on port | none |
| `test_tc63_S3exp59_update_bucket_fspath_non_gpfs_path_negative` | pending | — | TBD on port | none |
| `test_tc64_S3exp60_update_bucket_fspath_regular_case` | pending | — | TBD on port | none |
| `test_tc65_S3exp61_update_bucket_fspath_existing_directory` | pending | — | TBD on port | none |
| `test_tc66_S3exp63_update_bucket_fspath_regular_case_s3api` | pending | — | TBD on port | none |
| `test_tc67_S3exp64_update_bucket_fspath_regular_case_aws_s3_mb` | pending | — | TBD on port | none |
| `test_tc68_upload_listing_nd_sync_object_from_fs_path` | pending | — | TBD on port | none |
| `test_tc69_upload_listing_nd_sync_object_from_afm_fs_path` | pending | — | TBD on port | none |
| `test_tc70_S3exp65_bucket_create_with_custom_bucket_path_header` | pending | — | TBD on port | none |
| `test_tc71_S3exp66_bucket_create_with_custom_bucket_path_header_username_nfs4acl` | pending | — | TBD on port | none |
| `test_tc72_S3exp67_bucket_create_with_nested_custom_bucket_path_negative` | pending | — | TBD on port | none |
| `test_tc73_S3exp68_bucket_create_with_multiple_custom_bucket_paths` | pending | — | TBD on port | none |

## test_mms3_config.py → `tests/s3/config/` (Phase 3) — 40 cases

| ces_s3 test | Status | zypper test | Validates | Gate |
|-------------|--------|-------------|-----------|------|
| `test_S3con01_mms3_enable_s3_protocol_list_config` | pending | — | TBD on port | none |
| `test_S3con03_mms3_change_fork_verify` | pending | — | TBD on port | none |
| `test_S3con04_mms3_change_fork_negative` | pending | — | TBD on port | none |
| `test_S3con54_mms3_change_fork_to_zero_verify` | pending | — | TBD on port | none |
| `test_S3con55_mms3_change_fork_string_value` | pending | — | TBD on port | none |
| `test_S3con05_mms3_change_MD5_verify` | pending | — | TBD on port | none |
| `test_S3con07_mms3_change_MD5_to_integer_verify` | pending | — | TBD on port | none |
| `test_S3con08_mms3_change_MD5_to_alphanumeric_verify` | pending | — | TBD on port | none |
| `test_S3con09_mms3_change_debug_level_warn_verify` | pending | — | TBD on port | none |
| `test_S3con10_mms3_change_debug_level_nsfs_verify` | pending | — | TBD on port | none |
| `test_S3con11_mms3_change_debug_level_all_verify` | pending | — | TBD on port | none |
| `test_S3con12_mms3_change_debug_level_nsfs_verify` | pending | — | TBD on port | none |
| `test_S3con13_mms3_change_debug_level_unkown_verify` | pending | — | TBD on port | none |
| `test_S3con14_mms3_change_debug_level_integer_verify` | pending | — | TBD on port | none |
| `test_S3con15_mms3_change_debug_level_nsfs5_verify` | pending | — | TBD on port | none |
| `test_S3con16_mms3_change_enable_http_verify_IO` | pending | — | TBD on port | none |
| `test_S3con17_mms3_change_enable_http_alphanumeric_port_alphanumeric` | pending | — | TBD on port | none |
| `test_S3con19_mms3_change_https_port_verify_IO` | pending | — | TBD on port | none |
| `test_S3con20_mms3_change_https_port_negative` | pending | — | TBD on port | none |
| `test_S3con47_mms3_change_LOG_TO_STDERR_ENABLED` | pending | — | TBD on port | none |
| `test_S3con49_mms3_change_LOG_TO_SYSLOG_ENABLED` | pending | — | TBD on port | none |
| `test_S3con50_mms3_change_NC_DISABLE_ACCESS_CHECK` | pending | — | TBD on port | none |
| `test_S3con32_mms3_change_UV_THREADPOOL_SIZE_8_verify` | pending | — | TBD on port | none |
| `test_S3con33_mms3_change_UV_THREADPOOL_SIZE_1024_verify` | pending | — | TBD on port | none |
| `test_S3con34_mms3_change_UV_THREADPOOL_SIZE_Negative` | pending | — | TBD on port | none |
| `test_S3back56_mms3_config_backup_restore_end_to_end_workflow` | pending | — | TBD on port | none |
| `test_BN001_mms3_config_change_notification_frequency_invalid_values` | pending | — | TBD on port | none |
| `test_BN002_mms3_config_change_notification_frequency_integer` | pending | — | TBD on port | none |
| `test_BN003_mms3_config_change_notification_log_dir_invalid_values` | pending | — | TBD on port | none |
| `test_BN004_mms3_config_change_notification_log_dir_valid_value_dir_absent` | pending | — | TBD on port | none |
| `test_BN005_mms3_config_change_notification_log_dir_valid_value_dir_present` | pending | — | TBD on port | none |
| `test_BN006_mms3_config_change_notification_log_dir_empty_value` | pending | — | TBD on port | none |
| `test_BLCC006_change_dir_path_to_cesSharedRoot_and_gpfs_path` | pending | — | TBD on port | none |
| `test_BLCC0010_change_delay_limit_to_invalid_value` | pending | — | TBD on port | none |
| `test_BLCC0015_change_run_time_param_to_greater_than_24_hours` | pending | — | TBD on port | none |
| `test_BLCC0016_change_run_time_param_to_string_value` | pending | — | TBD on port | none |
| `test_BLCC0017_change_run_time_param_to_negative_value` | pending | — | TBD on port | none |
| `test_BLCC0018_check_Default_configuration_TIMEOUT_MS_is_8hrs` | pending | — | TBD on port | none |
| `test_BLCC021_change_timeout_to_invalid_value` | pending | — | TBD on port | none |
| `test_BLCC022_change_timeout_to_value_more_than_24_hours` | pending | — | TBD on port | none |

## test_s3api.py → `tests/s3/api/` (Phase 4) — 14 cases

| ces_s3 test | Status | zypper test | Validates | Gate |
|-------------|--------|-------------|-----------|------|
| `test_tc01_create_bucket_api` | pending | — | TBD on port | none |
| `test_tc02_list_objects_api` | pending | — | TBD on port | none |
| `test_tc03_list_objectsv2_api` | pending | — | TBD on port | none |
| `test_tc04_delete_bucket_api` | pending | — | TBD on port | none |
| `test_tc05_head_object_head_bucket_api` | pending | — | TBD on port | none |
| `test_tc06_list_buckets_api` | pending | — | TBD on port | none |
| `test_tc07_put_object_api` | pending | — | TBD on port | none |
| `test_tc08_get_object_api` | pending | — | TBD on port | none |
| `test_tc09_head_object_api` | pending | — | TBD on port | none |
| `test_tc10_copy_object_api` | pending | — | TBD on port | none |
| `test_tc11_copy_object_with_metadata_change` | pending | — | TBD on port | none |
| `test_tc12_object_tagging_all` | pending | — | TBD on port | none |
| `test_tc13_presigned_url_get_put_expiration` | pending | — | TBD on port | none |
| `test_tc14_presigned_url_advanced_scenarios` | pending | — | TBD on port | none |

## test_boto3.py → `tests/s3/api/` (Phase 4) — 7 cases

| ces_s3 test | Status | zypper test | Validates | Gate |
|-------------|--------|-------------|-----------|------|
| `test01_create_bucket_boto3` | pending | — | TBD on port | none |
| `test02_list_bucket_boto3` | pending | — | TBD on port | none |
| `test03_upload_object_boto3` | pending | — | TBD on port | none |
| `test04_download_object_boto3` | pending | — | TBD on port | none |
| `test05_list_object_boto3` | pending | — | TBD on port | none |
| `test06_delete_object_boto3` | pending | — | TBD on port | none |
| `test07_copy_object_between_buckets` | pending | — | TBD on port | none |

## test_iam.py → `tests/s3/iam/` (Phase 5) — 12 cases

| ces_s3 test | Status | zypper test | Validates | Gate |
|-------------|--------|-------------|-----------|------|
| `test_s3iam01_IAM_create_user_with_access_key` | pending | — | TBD on port | none |
| `test_s3iam01A_IAM_create_user_with_path` | pending | — | TBD on port | none |
| `test_s3iam02_IAM_get_user` | pending | — | TBD on port | none |
| `test_s3iam03_IAM_update_username_of_user` | pending | — | TBD on port | none |
| `test_s3iam05_IAM_delete_user_without_access_key` | pending | — | TBD on port | none |
| `test_s3iam06_IAM_delete_user_with_access_key` | pending | — | TBD on port | none |
| `test_s3iam09_IAM_create_access_key_multiple_time` | pending | — | TBD on port | none |
| `test_s3iam11_apply_policy_and_check_access` | pending | — | TBD on port | none |
| `test_s3iam12_access_bucket_from_diff_user` | pending | — | TBD on port | none |
| `test_s3iam13_duplicate_username` | pending | — | TBD on port | none |
| `test_s3iam14_cross_account_bucket_access` | pending | — | TBD on port | none |
| `test_s3iam15_duplicate_bucket_name_of_same_user` | pending | — | TBD on port | none |

## test_bucket_lifecycle.py → `tests/s3/lifecycle/` (Phase 6) — 3 cases

| ces_s3 test | Status | zypper test | Validates | Gate |
|-------------|--------|-------------|-----------|------|
| `test_xyz_blc_expiration_with_prefix_and_days` | pending | — | TBD on port | none |
| `test_xyz_blc_expiration_with_prefix_and_days_Remote_FS` | pending | — | TBD on port | none |
| `test_xyz_blc_incomplete_multipart_upload_prefix` | pending | — | TBD on port | none |

**Total inventoried:** 202

## Already built in zypper (not from ces_s3 1:1)

See [s3-test-coverage.md](s3-test-coverage.md) for sanity/integrity/multipart/auth/concurrency/versioning/transport/multiprotocol/e2e — keep these while porting.
