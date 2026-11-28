from django.urls import path

from .views import index, auth, misc, admin, music, speech, curriculum, webserver, jetbrains, dance, enrollment, shark

urlpatterns = [
    path('', index.index, name='index'),
    path('tv', index.tv, name='tv'),

    path('login/', auth.login, name='login'),
    path('logout/', auth.logout, name='logout'),
    path('auth/google', auth.google, name='google_callback'),
    path('auth/spotify', auth.spotify_response, name='spotify_callback'),
    path('auth/jetbrains/userdata', jetbrains.userdata, name='jetbrains_userdata'),

    path('admin/', admin.admin, name='admin'),
    path('admin/setflag/', admin.set_flag, name='set_flag'),
    path('admin/help/', admin.help_admin, name='help_admin'),
    path('admin/help/json', admin.help_api, name='help_api'),
    path('admin/rosters/', admin.rosters, name='rosters'),
    path('admin/enrollment/', enrollment.index, name='enrollment_index'),
    path('admin/enrollment/course/new/', enrollment.course_new, name='enrollment_course_new'),
    path('admin/enrollment/course/<int:pk>/', enrollment.course_detail, name='enrollment_course'),
    path('admin/enrollment/course/<int:pk>/edit/', enrollment.course_edit, name='enrollment_course_edit'),
    path('admin/enrollment/course/<int:pk>/delete/', enrollment.course_delete, name='enrollment_course_delete'),
    path('admin/enrollment/student/<int:pk>/', enrollment.student_detail, name='enrollment_student'),
    path('admin/enrollment/enroll/', enrollment.enroll, name='enrollment_enroll'),
    path('admin/enrollment/unenroll/', enrollment.unenroll, name='enrollment_unenroll'),
    path('admin/shark/', shark.index, name='shark_index'),
    path('admin/shark/bulk/', shark.bulk_create, name='shark_bulk_create'),
    path('admin/shark/<int:pk>/', shark.project_detail, name='shark_project'),
    path('admin/shark/<int:pk>/edit/', shark.project_edit, name='shark_project_edit'),
    path('admin/shark/<int:pk>/delete/', shark.project_delete, name='shark_project_delete'),
    path('admin/shark/<int:pk>/members/add/', shark.add_members, name='shark_add_members'),
    path('admin/shark/<int:pk>/members/remove/', shark.remove_member, name='shark_remove_member'),
    path('admin/music/queue/', music.music_queue, name='music_queue'),
    path('admin/music/approved/', music.all_approved_songs, name='music_approved'),
    path('admin/music/search/', music.search_table, name='spotify_search'),
    path('admin/music/add/', music.add_song, name='spotify_add'),
    path('admin/music/preview/', music.queue_song, name='spotify_queue'),
    path('admin/music/deny/', music.deny_song, name='spotify_deny'),

    path('speech/evals/view/', speech.view_evals, name='speech_view_evals'),
    path('speech/evals/all/', speech.all_evals, name='speech_all_evals'),
    path('speech/evals/approve/', speech.approve_rating, name='speech_approve_rating'),
    path('speech/evals/approve/all/', speech.approve_all, name='speech_approve_all'),
    path('speech/rubrics/', speech.rubrics, name='speech_rubrics'),
    path('speech/rubrics/active/', speech.set_active, name='speech_set_active'),
    path('speech/rubrics/publish/', speech.set_published, name='speech_set_published'),

    path('music/nowplaying/', music.get_now_playing, name='now_playing'),
    path('music/nowplaying/json/', music.get_now_playing_json, name='now_playing_json'),
    path('music/next/json/', music.get_next_song_json, name='now_playing_json'),
    path('music/playpause/', music.do_play_pause, name='now_playing_json'),
    path('music/skiptrack/', music.do_skip, name='skip_track'),

    path('webserver/instructions/', webserver.instructions, name='webserver_guide'),
    path('webserver/all_creds/', webserver.all_table, name='webserver_all'),
    path('webserver/ssl_roster/', webserver.ssl_roster, name='webserver_ssl_roster'),

    path('pycharm/instructions/', jetbrains.setup_instructions, name='jetbrains_setup_instructions'),

    path('cn/', curriculum.index),
    path('cn/bigqr/', curriculum.big_qr),

    path('dance', dance.dance_index, name='dance_index'),
    path('dance/search', dance.dance_search, name='dance_search'),
    path('dance/choose', dance.dance_choose, name='dance_choose'),
    path('dance/results', dance.dance_view, name='dance_view'),

    path('robotics', misc.redirect_robotics),
    path('8ba10e7f-748f-4599-929c-a83585ef8869', misc.back_to_work),
    path('aipd', misc.aipd),

    path('do/', misc.misc_action, name='misc_action'),
    path('dev/', index.dev, name='dev'),
]
